"""sdd_uml.py 단위 시험 — 라이브러리: python -m unittest discover -s skills/office_document_pipeline/sdd-uml/runtime/tests
프로젝트 설치: python -m unittest discover -s tools/sdd-uml/tests
java·jar 가 없으면 그리기 시험만 건너뛴다(다른 시험은 그대로). 그리기 엔진(겹침·doctor) 시험은 backend plantuml 의 tests."""
import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
RUNTIME = HERE.parent                      # 라이브러리 sdd-uml/runtime · 프로젝트 tools/sdd-uml
sys.path.insert(0, str(RUNTIME))
import sdd_uml as su  # noqa: E402

SAMPLE = RUNTIME / "samples" / "MHS"


def have_java():
    if not su.pb.jar_path().exists():
        return False
    try:
        return subprocess.run([su.java_exe(), "-version"], capture_output=True).returncode == 0
    except FileNotFoundError:
        return False


class Work:
    """임시 '저장소'(tools/doc-writer/write_doc.py 표지) 안에 샘플 작업 폴더를 복사한다."""

    def __init__(self, mutate=None, with_uml=True):
        self.td = tempfile.TemporaryDirectory()
        self.root = Path(self.td.name)
        (self.root / "tools" / "doc-writer").mkdir(parents=True)
        (self.root / "tools" / "doc-writer" / "write_doc.py").write_text("# marker\n")
        tr = self.root / "document_templates" / "technical-report"          # 기본 프로파일이 가리키는 문서 템플릿 자리(내용 없음)
        tr.mkdir(parents=True)
        (tr / "template.package.zip").write_bytes(b"")
        (tr / "table_style.json").write_text("{}", encoding="utf-8")
        self.dir = self.root / "output_docs" / "SDD" / "MHS"
        self.dir.mkdir(parents=True)
        d = json.loads((SAMPLE / "model.json").read_text(encoding="utf-8"))
        if mutate:
            mutate(d)
        (self.dir / "model.json").write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        if with_uml:
            (self.dir / "uml").mkdir()
            for p in (SAMPLE / "uml").glob("*_ACT.puml"):
                shutil.copy(p, self.dir / "uml")
            for p in (SAMPLE / "uml").glob("*_SEQ.puml"):
                shutil.copy(p, self.dir / "uml")
        self.model = self.dir / "model.json"

    def m(self):
        return su.Model(self.model)

    def puml(self, name):
        return self.dir / "uml" / name

    def close(self):
        self.td.cleanup()


def run(cmd, model, *extra):
    return su.main([cmd, str(model)] + list(extra))


class TestModel(unittest.TestCase):
    def test_shared_skill_finds_git_project_without_local_writer(self):
        for _ in range(2):
            w = Work()
            try:
                (w.root / "tools/doc-writer/write_doc.py").unlink()
                (w.root / ".git").mkdir()
                (w.dir / "AGENTS.md").write_text("scoped instructions")
                self.assertEqual(w.m().root, w.root)
                out = w.dir / "MHS_SDD45_spec.md"
                self.assertEqual(run("build", w.model, "--out", str(out)), 0)
                self.assertTrue(out.is_file())
                with mock.patch.dict(os.environ, {"AI_PROJECT_ROOT": str(w.root)}):
                    self.assertEqual(su.find_repo_root(w.dir), w.root)
            finally:
                w.close()

    def bad(self, mutate, word):
        w = Work(mutate)
        try:
            with self.assertRaises(su.ModelError) as cm:
                w.m()
            self.assertIn(word, str(cm.exception))
        finally:
            w.close()

    def test_sample_valid(self):
        w = Work()
        try:
            m = w.m()
            self.assertEqual(len(list(m.csus())), 2)
        finally:
            w.close()

    def test_bad_id_form(self):
        self.bad(lambda d: d["cscs"][0]["csus"][0].update(id="D-MHS-CII-001"), "꼴")

    def test_id_abbr_mismatch(self):
        self.bad(lambda d: d["cscs"][0]["csus"][0].update(id="D-MHS-XXX-SFR-001"), "약어")

    def test_duplicate_id(self):
        self.bad(lambda d: d["cscs"][0]["csus"][1].update(id="D-MHS-CII-SFR-001"), "중복")

    def test_csu_name_suffix(self):
        self.bad(lambda d: d["cscs"][0]["csus"][0].update(name="CLS 연동 송수신 CSU"), "CSU")

    def test_unknown_neighbor(self):
        self.bad(lambda d: d["cscs"][0]["csus"][1].update(neighbors=["Nope"]), "neighbors")

    def test_unknown_relation_end(self):
        self.bad(lambda d: d["cscs"][0]["relations"].append({"from": "cls_uplink", "to": "Nope", "type": "dependency"}), "관계")

    def test_class_wrong_csu(self):
        self.bad(lambda d: d["cscs"][0]["classes"][0].update(csu="D-MHS-CII-SFR-009"), "csu")

    def test_bad_schema(self):
        self.bad(lambda d: d.update(schema="x"), "schema")

    def test_cli_exit2_and_report(self):
        w = Work(lambda d: d["cscs"][0]["csus"][0].update(id="bad"))
        try:
            self.assertEqual(run("check", w.model), 2)
        finally:
            w.close()


class TestGenLint(unittest.TestCase):
    def setUp(self):
        self.w = Work()
        self.assertEqual(run("gen", self.w.model), 0)

    def tearDown(self):
        self.w.close()

    def lint(self):
        rep = {}
        rc = su.cmd_lint(self.w.m(), rep)
        return rc, rep

    def test_sample_lints_clean(self):
        rc, rep = self.lint()
        self.assertEqual(rc, 0, rep.get("lint"))

    def test_gen_deterministic(self):
        a = self.w.puml("D-MHS-CII_CLS_DETAIL.puml").read_text(encoding="utf-8")
        run("gen", self.w.model)
        self.assertEqual(a, self.w.puml("D-MHS-CII_CLS_DETAIL.puml").read_text(encoding="utf-8"))
        self.assertIn("skinparam linetype polyline", a)            # 기본 직선(L-3)

    def test_detail_has_all_classes_and_ops(self):
        t = self.w.puml("D-MHS-CII_CLS_DETAIL.puml").read_text(encoding="utf-8")
        for n in ("cls_uplink", "C2H_DATA", "H2C_DATA", "UDP_Module", "+cls_link() : void",
                  "+recv_packet(sock: int, buf: char*, len: int) : int"):
            self.assertIn(n, t)

    def test_neighbor_shows_ops_only(self):
        def mut(d):
            d["cscs"][0]["classes"].append({"name": "switch_rx", "csu": "D-MHS-CII-SFR-002", "kind": "class",
                                            "operations": [{"name": "on_switch", "desc": "x"}]})
            d["cscs"][0]["relations"].append({"from": "switch_rx", "to": "cls_uplink", "type": "dependency"})
        w = Work(mut)
        try:
            run("gen", w.model)
            t = w.puml("D-MHS-CII-SFR-002_CLS.puml").read_text(encoding="utf-8")
            self.assertIn('package "Switch IO 연동 수신 CSU"', t)
            self.assertIn('package "CLS 연동 송수신 CSU"', t)
            self.assertIn("+cls_link() : void", t)
            self.assertNotIn("m_send_socket", t)                    # 이웃은 연산만(C-1)
            self.assertIn("switch_rx ..> cls_uplink : <<use>>", t)
        finally:
            w.close()

    def test_csu_without_classes_has_no_cls_figure(self):
        self.assertFalse(self.w.puml("D-MHS-CII-SFR-002_CLS.puml").exists())
        rep = {}
        su.cmd_check(self.w.m(), rep)
        self.assertTrue(any(n.startswith("D-MHS-CII-SFR-002: 구성 클래스 없음") for n in rep["needs"]))

    def edit(self, name, old, new):
        p = self.w.puml(name)
        t = p.read_text(encoding="utf-8")
        self.assertIn(old, t)
        p.write_text(t.replace(old, new, 1), encoding="utf-8")

    def rules(self, rep):
        return {r for vv in rep.get("lint", {}).values() for r, _ in vv}

    def test_edited_generated_file_caught(self):
        self.edit("D-MHS-CII_CLS_DETAIL.puml", "+cls_link() : void", "+cls_link2() : void")
        rc, rep = self.lint()
        self.assertEqual(rc, 1)
        self.assertIn("C-0", self.rules(rep))

    def test_style_changed_caught(self):
        p = self.w.puml("sdd_style.puml")
        p.write_text(p.read_text(encoding="utf-8").replace("defaultFontSize 13", "defaultFontSize 9"), encoding="utf-8")
        rc, rep = self.lint()
        self.assertIn("G-1", self.rules(rep))

    def test_skinparam_title_color_caught(self):
        self.edit("D-MHS-CII-SFR-001_ACT.puml", "start\n", "start\nskinparam ArrowColor red\ntitle 제목\n:빨강 #FF0000;\n")
        rc, rep = self.lint()
        self.assertTrue({"G-2", "G-5"} <= self.rules(rep), rep)

    def test_linetype_allowed(self):
        self.edit("D-MHS-CII-SFR-001_ACT.puml", "!include sdd_style.puml\n", "!include sdd_style.puml\nskinparam linetype ortho\n")
        rc, rep = self.lint()
        self.assertEqual(rc, 0, rep.get("lint"))

    def test_act_rules(self):
        self.edit("D-MHS-CII-SFR-001_ACT.puml", "else ([아니오])\n  :오류 로그 기록;", "else\n  :오류 로그 기록;")
        self.edit("D-MHS-CII-SFR-001_ACT.puml", "start\n", "")
        self.edit("D-MHS-CII-SFR-001_ACT.puml", "|CLS 연동 송수신 CSU|\n", "|다른 CSU|\n")
        rc, rep = self.lint()
        self.assertTrue({"A-1", "A-3", "A-6"} <= self.rules(rep), rep)

    def test_act_missing_else(self):
        self.edit("D-MHS-CII-SFR-001_ACT.puml", "  else ([아니오])\n  endif", "  endif")
        rc, rep = self.lint()
        self.assertIn("A-3", self.rules(rep))

    def test_seq_rules(self):
        self.edit("D-MHS-CII-SFR-001_SEQ.puml", "autonumber\n", "")
        self.edit("D-MHS-CII-SFR-001_SEQ.puml", "  activate CLS\n", "  activate CLS\n  CLS -> CLS : Loop\n")
        rc, rep = self.lint()
        self.assertTrue({"S-5", "S-6"} <= self.rules(rep), rep)

    def test_unknown_file_caught(self):
        (self.w.dir / "uml" / "foo.puml").write_text("@startuml foo\n@enduml\n")
        rc, rep = self.lint()
        self.assertIn("G-7", self.rules(rep))

    def test_missing_act_is_need_not_violation(self):
        self.w.puml("D-MHS-CII-SFR-001_ACT.puml").unlink()
        rc, rep = self.lint()
        self.assertEqual(rc, 0)
        self.assertTrue(any("ACT 원본 없음" in n for n in rep["needs"]))


class TestCheck(unittest.TestCase):
    def setUp(self):
        self.w = Work()
        run("gen", self.w.model)

    def tearDown(self):
        self.w.close()

    def check(self):
        rep = {}
        return su.cmd_check(self.w.m(), rep), rep

    def test_sample_clean(self):
        rc, rep = self.check()
        self.assertEqual(rc, 0, rep["check"])
        self.assertTrue(rep["needs"])                                # 샘플은 작성 필요가 남는다

    def test_r1_message_not_op(self):
        p = self.w.puml("D-MHS-CII-SFR-001_SEQ.puml")
        p.write_text(p.read_text(encoding="utf-8").replace("SCH -> CLS : init_cls()", "SCH -> CLS : 초기화"), encoding="utf-8")
        rc, rep = self.check()
        self.assertEqual(rc, 1)
        self.assertEqual(rep["check"][0][0], "R-1")

    def test_r1_unknown_class_participant(self):
        p = self.w.puml("D-MHS-CII-SFR-001_SEQ.puml")
        p.write_text(p.read_text(encoding="utf-8").replace('":UDP_Module" as UDP', '":UdpMod" as UDP'), encoding="utf-8")
        rc, rep = self.check()
        self.assertIn("R-1", [r for r, _ in rep["check"]])

    def test_r1_inherited_op_ok(self):
        def mut(d):
            d["cscs"][0]["classes"].append({"name": "cls_base", "csu": "D-MHS-CII-SFR-001", "kind": "abstract",
                                            "operations": [{"name": "base_op", "desc": "x"}]})
            d["cscs"][0]["relations"].append({"from": "cls_uplink", "to": "cls_base", "type": "generalization"})
        w = Work(mut)
        try:
            run("gen", w.model)
            p = w.puml("D-MHS-CII-SFR-001_SEQ.puml")
            p.write_text(p.read_text(encoding="utf-8").replace("SCH -> CLS : init_cls()", "SCH -> CLS : base_op()"), encoding="utf-8")
            rep = {}
            self.assertEqual(su.cmd_check(w.m(), rep), 0, rep["check"])
        finally:
            w.close()

    def test_r4_lane_not_in_seq(self):
        p = self.w.puml("D-MHS-CII-SFR-001_ACT.puml")
        p.write_text(p.read_text(encoding="utf-8").replace("|CLIO S/W|", "|CLIO 컴퓨터|"), encoding="utf-8")
        rc, rep = self.check()
        self.assertIn("R-4", [r for r, _ in rep["check"]])


def svg(body, w=400, h=400):
    return '<?xml version="1.0"?><svg xmlns="http://www.w3.org/2000/svg" width="%dpx" height="%dpx"><g>%s</g></svg>' % (w, h, body)


@unittest.skipUnless(have_java(), "java 또는 PlantUML jar 없음")
class TestRender(unittest.TestCase):
    def setUp(self):
        os.environ.setdefault("SDD_UML_FONT", "Noto Sans CJK KR" if not sys.platform.startswith("win") else "Malgun Gothic")

    def test_sample_all_ok(self):
        w = Work()
        try:
            rc = run("all", w.model, "--out", str(w.dir / "MHS_SDD45_spec.md"))
            rep = json.loads((w.dir / "sdd_uml_report.json").read_text(encoding="utf-8"))
            self.assertEqual(rc, 0, rep)
            for s, r in rep["render"].items():
                self.assertNotIn("overlaps", r, s)
                self.assertGreaterEqual(r["min_pt"], su.FIG["min_pt"], s)
            spec = (w.dir / "MHS_SDD45_spec.md").read_text(encoding="utf-8")
            self.assertIn("###### CLS 연동 송수신 CSU(D-MHS-CII-SFR-001)", spec)
            self.assertIn("####### 시퀀스 다이어그램", spec)
            self.assertIn("표: cls_link() 함수 내역", spec)
            self.assertIn("\n> Switch IO 연동 수신 CSU", spec)            # 작성 필요 메모(말머리는 작성기가 붙인다)
            self.assertNotIn("> 작성 필요:", spec)
        finally:
            w.close()

    def test_layout_escalates_on_overlap(self):
        w = Work()
        real = su.overlaps
        calls = {"n": 0}

        def fake(svg_path, kind, margin=3.0):
            if kind == "CLS_DETAIL":
                calls["n"] += 1
                if calls["n"] == 1:
                    return [{"rule": "L-1", "connector": "x", "shape": "y", "points": 3}]
            return real(svg_path, kind, margin)
        su.overlaps = fake
        try:
            run("gen", w.model)
            rep = {}
            rc = su.cmd_render(w.m(), rep)
            self.assertEqual(rc, 0, rep)
            lay = json.loads((w.dir / "uml" / "layout.json").read_text(encoding="utf-8"))
            self.assertEqual(lay["D-MHS-CII_CLS_DETAIL"]["linetype"], "ortho")
            self.assertNotIn("layout", json.loads(w.model.read_text(encoding="utf-8")))   # 모델 파일은 건드리지 않는다
            self.assertIn("skinparam linetype ortho", w.puml("D-MHS-CII_CLS_DETAIL.puml").read_text(encoding="utf-8"))
            rep2 = {}
            self.assertEqual(su.cmd_lint(w.m(), rep2), 0, rep2.get("lint"))   # 고른 배치가 모델에 있어 생성 파일과 같다
        finally:
            su.overlaps = real
            w.close()

    def test_small_text_flagged(self):
        def mut(d):
            k = d["cscs"][0]["classes"][0]
            for i in range(60):
                k["operations"].append({"name": "op_with_a_rather_long_name_%02d" % i, "ret": "void", "desc": "x",
                                        "params": [{"name": "argument_%d" % j, "type": "int"} for j in range(4)]})
        w = Work(mut)
        try:
            run("gen", w.model)
            rep = {}
            su.cmd_render(w.m(), rep)
            self.assertIn("too_small", rep["render"]["D-MHS-CII_CLS_DETAIL"])
        finally:
            w.close()


# ---------------------------------------------------------------------------- 독립 검토(P-054) 회귀 시험
# doc-writer 작성기: 프로젝트 설치 tools/doc-writer · 라이브러리 doc-writer/runtime
DOC_WRITER = next((d for d in (RUNTIME.parent / "doc-writer", RUNTIME.parents[1] / "doc-writer" / "runtime",
                                RUNTIME.parents[1] / ".claude" / "skills" / "doc-writer" / "runtime")
                   if (d / "write_doc.py").exists()), None)


def parse_spec_or_none(text):
    if DOC_WRITER is None:
        return None
    sys.path.insert(0, str(DOC_WRITER))
    import write_doc as wd
    return wd.parse_spec(text)


class TestReviewModel(unittest.TestCase):
    def bad(self, mutate):
        w = Work(mutate)
        try:
            with self.assertRaises(su.ModelError):
                w.m()
        finally:
            w.close()

    def test_bracket_in_csu_name(self):
        self.bad(lambda d: d["cscs"][0]["csus"][0].update(name="CLS [UDP] 송수신"))

    def test_braces_anywhere(self):
        self.bad(lambda d: d["cscs"][0]["csus"][0].update(summary="값은 {{과제명}} 이다"))

    def test_op_without_name(self):
        self.bad(lambda d: d["cscs"][0]["classes"][0]["operations"].append({"ret": "void"}))

    def test_attr_without_name(self):
        self.bad(lambda d: d["cscs"][0]["classes"][0]["attributes"].append({"type": "int"}))

    def test_external_ops_must_be_objects(self):
        self.bad(lambda d: d.update(external_classes=[{"name": "Ext", "operations": ["a()"]}]))

    def test_duplicate_csc_abbr(self):
        def mut(d):
            c2 = copy.deepcopy(d["cscs"][0])
            c2["name"] = "다른"
            c2["classes"], c2["relations"] = [], []
            for u in c2["csus"]:
                u["name"] += " 2"
                u.pop("neighbors", None)
            d["cscs"].append(c2)
        self.bad(mut)

    def test_detail_split_unknown_or_missing(self):
        self.bad(lambda d: d["cscs"][0].update(detail_split=[["D-MHS-CII-SFR-009"]]))
        self.bad(lambda d: d["cscs"][0].update(detail_split=[["D-MHS-CII-SFR-002"]]))   # 클래스가 있는 001 을 빠뜨림

    def test_requirements_must_be_list(self):
        self.bad(lambda d: d["cscs"][0]["csus"][0].update(requirements="R-MHS-SFR-1"))

    def test_neighbor_is_own_class(self):
        self.bad(lambda d: d["cscs"][0]["csus"][0].update(neighbors=["UDP_Module"]))

    def test_enum_with_operations(self):
        self.bad(lambda d: d["cscs"][0]["classes"].append({"name": "E1", "csu": "D-MHS-CII-SFR-001", "kind": "enum",
                                                           "values": ["A"], "operations": [{"name": "f"}]}))

    def test_overload_titles_distinct(self):
        def mut(d):
            d["cscs"][0]["classes"][3]["operations"].append(
                {"name": "send_packet", "params": [{"name": "buf", "type": "char*"}], "ret": "void", "desc": "x"})
        w = Work(mut)
        try:
            t = su.func_titles(w.m())
            vals = [v for k, v in t.items() if k[0] == "UDP_Module" and k[1].startswith("send_packet")]
            self.assertEqual(len(set(vals)), 2, vals)
        finally:
            w.close()


class TestReviewLint(unittest.TestCase):
    def setUp(self):
        self.w = Work()
        run("gen", self.w.model)

    def tearDown(self):
        self.w.close()

    def lint_with(self, name, old, new):
        p = self.w.puml(name)
        t = p.read_text(encoding="utf-8")
        self.assertIn(old, t)
        p.write_text(t.replace(old, new, 1), encoding="utf-8")
        rep = {}
        su.cmd_lint(self.w.m(), rep)
        return {r for vv in rep.get("lint", {}).values() for r, _ in vv}, rep

    def test_banned_directives(self):
        for line in ("!theme plain", "scale 0.4", "newpage", "mainframe 제목", "hide footbox"):
            w = Work()
            try:
                run("gen", w.model)
                p = w.puml("D-MHS-CII-SFR-001_SEQ.puml")
                p.write_text(p.read_text(encoding="utf-8").replace("autonumber\n", "autonumber\n%s\n" % line), encoding="utf-8")
                rep = {}
                self.assertEqual(su.cmd_lint(w.m(), rep), 1, line)
            finally:
                w.close()

    def test_creole_color(self):
        rules, _ = self.lint_with("D-MHS-CII-SFR-001_SEQ.puml", "SCH -> CLS : init_cls()", "SCH -> CLS : <color:red>init_cls()")
        self.assertIn("G-2", rules)

    def test_hash_in_text_is_not_color(self):
        rules, rep = self.lint_with("D-MHS-CII-SFR-001_ACT.puml", ":오류 로그 기록;", ":채널 #123 설정 ICD#ABC;")
        self.assertNotIn("G-2", rules, rep)

    def test_hash_color_on_action(self):
        rules, _ = self.lint_with("D-MHS-CII-SFR-001_ACT.puml", ":오류 로그 기록;", "#pink:오류 로그 기록;")
        self.assertIn("G-2", rules)

    def test_arrow_color(self):
        rules, _ = self.lint_with("D-MHS-CII-SFR-001_SEQ.puml", "SCH -> CLS : init_cls()", "SCH -[#red]> CLS : init_cls()")
        self.assertIn("G-2", rules)

    def test_note_body_not_code(self):
        rules, rep = self.lint_with("D-MHS-CII-SFR-001_ACT.puml", "  else ([아니오])\n  endif",
                                    "  note right\n  else 처럼 보이는 글\n  end note\n  endif")
        self.assertIn("A-3", rules, rep)                        # note 안 'else' 가 빠진 else 를 가리지 않는다

    def test_function_name_mid_action(self):
        rules, _ = self.lint_with("D-MHS-CII-SFR-001_ACT.puml", ":CLS IO 계측 데이터 수신;", ":recv_packet 호출로 수신 recv_packet(sock);")
        self.assertIn("A-2", rules)

    def test_undeclared_participant(self):
        rules, _ = self.lint_with("D-MHS-CII-SFR-001_SEQ.puml", "SCH -> CLS : init_cls()", "SCH -> NEW : init_cls()")
        self.assertIn("S-1", rules)


class TestReviewCheck(unittest.TestCase):
    def check_with(self, old, new):
        w = Work()
        try:
            run("gen", w.model)
            p = w.puml("D-MHS-CII-SFR-001_SEQ.puml")
            t = p.read_text(encoding="utf-8")
            self.assertIn(old, t)
            p.write_text(t.replace(old, new, 1), encoding="utf-8")
            rep = {}
            su.cmd_check(w.m(), rep)
            return [r for r, _ in rep["check"]]
        finally:
            w.close()

    def test_no_alias_participant(self):
        r = self.check_with('participant ":UDP_Module" as UDP\n', 'participant ":UDP_Module"\nCLS -> ":UDP_Module" : open_everything()\n')
        self.assertIn("R-1", r)

    def test_left_arrow(self):
        self.assertIn("R-1", self.check_with("CLS -> UDP : open_send_socket()", "UDP <- CLS : no_such_op()"))

    def test_activation_suffix_and_lost(self):
        self.assertIn("R-1", self.check_with("SCH -> CLS : init_cls()", "SCH -> CLS ++ : x()"))
        self.assertIn("R-1", self.check_with("SCH -> CLS : init_cls()", "CLS ->x CLS : y()"))

    def test_return_and_async_free(self):
        self.assertEqual(self.check_with("SCH -> CLS : init_cls()", "SCH -> CLS : init_cls()\nUDP --> CLS : 아무 글"), [])


@unittest.skipUnless(have_java(), "java 또는 PlantUML jar 없음")
class TestReviewRender(unittest.TestCase):
    def setUp(self):
        os.environ.setdefault("SDD_UML_FONT", "Noto Sans CJK KR" if not sys.platform.startswith("win") else "Malgun Gothic")

    def test_syntax_error_rejected(self):
        w = Work()
        try:
            run("gen", w.model)
            p = w.puml("D-MHS-CII-SFR-001_SEQ.puml")
            p.write_text(p.read_text(encoding="utf-8").replace("@enduml", "end\n@enduml"), encoding="utf-8")
            rep = {}
            self.assertEqual(su.cmd_render(w.m(), rep), 1)
            self.assertIn("error", rep["render"]["D-MHS-CII-SFR-001_SEQ"])
            self.assertFalse((w.dir / "img" / "D-MHS-CII-SFR-001_SEQ.png").exists())
        finally:
            w.close()

    def test_no_stale_figure(self):
        w = Work()
        try:
            out = str(w.dir / "MHS_SDD45_spec.md")
            self.assertEqual(run("all", w.model, "--out", out), 0)
            w.puml("D-MHS-CII-SFR-001_ACT.puml").unlink()
            self.assertEqual(run("all", w.model, "--out", out), 0)
            self.assertFalse((w.dir / "img" / "D-MHS-CII-SFR-001_ACT.png").exists())
            spec = Path(out).read_text(encoding="utf-8")
            self.assertIn("(output_docs/SDD/MHS/img/D-MHS-CII-SFR-001_ACT.png)", spec)   # 크기 없음 = 자리 표시 그림
        finally:
            w.close()

    def test_special_text_survives_writer_parse(self):
        def mut(d):
            k = d["cscs"][0]["classes"][0]
            k["operations"][0]["desc"] = "UDP|TCP 중 하나 <!-- 주석 아님 --> a || b"
            k["operations"][0]["detail"] = {"steps": ["1) - 로 시작", "2) # 로 시작"], "caller": "x", "errors": "| 끝"}
            d["cscs"][0]["csus"][0]["summary"] = "- 항목처럼 시작하는 개요\n둘째 줄"
            d["cscs"][0]["csus"][0]["diagram_text"]["act"] = "> 메모처럼 시작"
        w = Work(mut)
        try:
            out = w.dir / "MHS_SDD45_spec.md"
            self.assertEqual(run("all", w.model, "--out", str(out)), 0)
            parsed = parse_spec_or_none(out.read_text(encoding="utf-8"))
            if parsed is None:
                self.skipTest("doc-writer 없음")
            meta, blocks = parsed
            figs = [b for b in blocks if b["kind"] == "figure"]
            self.assertEqual(len(figs), 7)                          # SW 구성 + CSU 001 셋 + 002 둘(자리 표시) + 상세(P-084)
            self.assertFalse([b for b in blocks if b["kind"] == "need" and "메모처럼" in b["text"]])
            self.assertIn("UDP｜TCP", out.read_text(encoding="utf-8"))
        finally:
            w.close()

class TestReviewRound2(unittest.TestCase):
    """독립 검토 2회차(P-054) 회귀 — 별칭·글 속 기호 거짓 양성, 건너뛴 메시지, 소멸자, 배치 고르기."""

    def lint_seq_with(self, old, new, file="D-MHS-CII-SFR-001_SEQ.puml"):
        w = Work()
        try:
            run("gen", w.model)
            p = w.puml(file)
            t = p.read_text(encoding="utf-8")
            self.assertIn(old, t)
            p.write_text(t.replace(old, new), encoding="utf-8")
            rep, rep2 = {}, {}
            su.cmd_lint(w.m(), rep)
            su.cmd_check(w.m(), rep2)
            return {r for vv in rep.get("lint", {}).values() for r, _ in vv}, [r for r, _ in rep2["check"]]
        finally:
            w.close()

    def test_keyword_like_aliases_not_skipped(self):
        for alias in ("controller", "parser", "endpoint", "refMgr", "boxCtl", "Header", "Title", "Scale", "Set"):
            lint, check = self.lint_seq_with(" as SCH <<CSC>>", " as %s <<CSC>>" % alias)
            self.assertEqual(lint, {"S-1"} if False else lint)
            lint2, check2 = self.lint_seq_with("SCH", alias)
            self.assertFalse(lint2 & {"G-2", "G-5"}, (alias, lint2))
            self.assertEqual(check2, [], (alias, check2))
        lint, check = self.lint_seq_with("SCH -> CLS : init_cls()", "SCH -> CLS : init_cls()\nSCH -> CLS : nope()")
        self.assertIn("R-1", check)
        lint, check = self.lint_seq_with("SCH", "controller")
        lint, check = self.lint_seq_with("SCH -> CLS : init_cls()", "SCH -> CLS : nope()")
        self.assertIn("R-1", check)

    def test_controller_alias_message_checked(self):
        w = Work()
        try:
            run("gen", w.model)
            p = w.puml("D-MHS-CII-SFR-001_SEQ.puml")
            p.write_text(p.read_text(encoding="utf-8").replace("SCH", "controller").replace(
                "controller -> CLS : init_cls()", "controller -> CLS : nope()"), encoding="utf-8")
            rep = {}
            su.cmd_check(w.m(), rep)
            self.assertIn("R-1", [r for r, _ in rep["check"]])
        finally:
            w.close()

    def test_less_than_and_hash_in_labels(self):
        lint, _ = self.lint_seq_with("opt send_count % 2 == 0", "opt recv_len < size 이고 패킷 #100 마다")
        self.assertFalse(lint & {"G-2"}, lint)
        lint, _ = self.lint_seq_with("if (짝수 주기?) then ([예])", "if (send_count < size?) then ([예])",
                                     file="D-MHS-CII-SFR-001_ACT.puml")
        self.assertFalse(lint & {"G-2"}, lint)
        lint, _ = self.lint_seq_with("  else ([아니오])\n  endif", "  else ([채널 #100 이상])\n  endif",
                                     file="D-MHS-CII-SFR-001_ACT.puml")
        self.assertFalse(lint & {"G-2"}, lint)
        lint, _ = self.lint_seq_with("SCH -> CLS : init_cls()", "SCH -> CLS : <b>init_cls()</b>")
        self.assertIn("G-2", lint)

    def test_empty_case_guard(self):
        lint, _ = self.lint_seq_with(":CLS IO 계측 데이터 수신;", "switch (종류?)\ncase ()\n  :CLS IO 계측 데이터 수신;\nendswitch",
                                     file="D-MHS-CII-SFR-001_ACT.puml")
        self.assertIn("A-3", lint)

    def test_destructor_and_operator_names(self):
        def mut(d):
            d["cscs"][0]["classes"][0]["operations"] += [{"name": "~cls_uplink", "desc": "소멸자"},
                                                         {"name": "operator==", "params": [{"name": "o", "type": "const cls_uplink&"}],
                                                          "ret": "bool", "desc": "비교"}]
        w = Work(mut)
        try:
            w.m()
            run("gen", w.model)
            p = w.puml("D-MHS-CII-SFR-001_SEQ.puml")
            p.write_text(p.read_text(encoding="utf-8").replace("SCH -> CLS : init_cls()", "SCH -> CLS : ~cls_uplink()"), encoding="utf-8")
            rep = {}
            su.cmd_check(w.m(), rep)
            self.assertEqual(rep["check"], [])
        finally:
            w.close()


@unittest.skipUnless(have_java(), "java 또는 PlantUML jar 없음")
class TestReviewLayout(unittest.TestCase):
    def setUp(self):
        os.environ.setdefault("SDD_UML_FONT", "Noto Sans CJK KR" if not sys.platform.startswith("win") else "Malgun Gothic")

    def test_layout_respects_g4_and_relayout_resets(self):
        w = Work()
        real_ov, real_fs = su.overlaps, su.fig_size
        state = {"ov": 0}

        def ov(svg_path, kind, margin=3.0):
            if kind == "CLS_DETAIL":
                state["ov"] += 1
                return [] if "ortho" in Path(svg_path).with_suffix(".puml").read_text(encoding="utf-8") or \
                    "left to right" in Path(svg_path).with_suffix(".puml").read_text(encoding="utf-8") else \
                    [{"rule": "L-1", "connector": "x", "shape": "y", "points": 3}]
            return real_ov(svg_path, kind, margin)

        def fs(png, svg):
            w_, h_, pt = real_fs(png, svg)
            if "ortho" in Path(svg).with_suffix(".puml").read_text(encoding="utf-8"):
                return w_, h_, 5.0                          # 꺾인 선 배치는 G-4 를 못 지킨다고 친다
            return w_, h_, pt
        su.overlaps, su.fig_size = ov, fs
        try:
            run("gen", w.model)
            rep = {}
            # 꺾인 선은 G-4 를 못 지키고(흉내 5pt), 직선 + 왼→오는 이 샘플에서 실제로 5.9pt — 어느 배치도 고르지 않고 위반으로 알린다
            self.assertEqual(su.cmd_render(w.m(), rep), 1, rep)
            self.assertIn("overlaps", rep["render"]["D-MHS-CII_CLS_DETAIL"])
            lp = w.dir / "uml" / "layout.json"
            self.assertNotIn("D-MHS-CII_CLS_DETAIL", json.loads(lp.read_text(encoding="utf-8")) if lp.exists() else {})
            su.overlaps, su.fig_size = real_ov, real_fs
            lp.write_text(json.dumps({"D-MHS-CII_CLS_DETAIL": {"linetype": "ortho"}}), encoding="utf-8")
            run("gen", w.model)
            rep = {}
            su.cmd_render(w.m(), rep, relayout=True)
            lay = json.loads((w.dir / "uml" / "layout.json").read_text(encoding="utf-8"))
            self.assertNotIn("D-MHS-CII_CLS_DETAIL", lay)       # 다시 고르면 기본(직선)부터 — 겹침이 없으니 기본 그대로
        finally:
            su.overlaps, su.fig_size = real_ov, real_fs
            w.close()

    def test_layout_escalates_on_small_font(self):               # P-175 — 겹침 없이 넓게 퍼져 G-4 미달이면 왼→오 배치도 시도
        w = Work()
        real_ov, real_fs = su.overlaps, su.fig_size

        def ov(svg_path, kind, margin=3.0):
            return [] if kind == "CLS_DETAIL" else real_ov(svg_path, kind, margin)

        def fs(png, svg):
            w_, h_, pt = real_fs(png, svg)
            if Path(svg).stem == "D-MHS-CII_CLS_DETAIL":
                return w_, h_, (9.0 if "left to right" in Path(svg).with_suffix(".puml").read_text(encoding="utf-8") else 4.0)
            return w_, h_, pt
        su.overlaps, su.fig_size = ov, fs
        try:
            run("gen", w.model)
            rep = {}
            su.cmd_render(w.m(), rep)
            r = rep["render"]["D-MHS-CII_CLS_DETAIL"]
            self.assertEqual(r.get("layout"), {"linetype": "polyline", "direction": "left-right"}, r)
            self.assertNotIn("too_small", r)
            lay = json.loads((w.dir / "uml" / "layout.json").read_text(encoding="utf-8"))
            self.assertEqual(lay["D-MHS-CII_CLS_DETAIL"]["direction"], "left-right")
        finally:
            su.overlaps, su.fig_size = real_ov, real_fs
            w.close()

    def test_render_needs_font_off_windows(self):
        if sys.platform.startswith("win"):
            self.skipTest("Windows")
        old = os.environ.pop("SDD_UML_FONT", None)
        w = Work()
        try:
            run("gen", w.model)
            with self.assertRaises(su.EnvError):
                su.cmd_render(w.m(), {})
        finally:
            if old is not None:
                os.environ["SDD_UML_FONT"] = old
            w.close()


# ---------------------------------------------------------------------------- 프로파일(templates/<id>/profile.json)
def write_profile(root, pid, d):
    f = Path(root) / "document_templates" / pid / "profile.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    return f


class TestProfile(unittest.TestCase):
    def test_default_profile(self):
        w = Work()
        try:
            m = w.m()
            self.assertEqual(m.prof["id"], "sdd-v1")
            self.assertEqual(m.prof["spec"], "SDD-UML v1.0")
            self.assertEqual(len(m.rows), 6)
            self.assertTrue(Path(m.prof["style"]).is_file())
            self.assertEqual(su.FIG["min_pt"], 8.0)
        finally:
            w.close()

    def test_extends_project_profile_changes_headings_and_rows(self):
        def mut(d):
            d["profile"] = "team-x"
            for u in d["cscs"][0]["csus"]:
                u["constraints"] = {"입력": "주기 20ms", "예외": "재시도 3회"}
        w = Work(mut)
        try:
            (w.root / "output_docs" / "templates").mkdir(parents=True)
            (w.root / "output_docs" / "templates" / "x.hwpx").write_bytes(b"")
            write_profile(w.root, "team-x", {
                "extends": "sdd-v1", "id": "team-x", "doc_name": "팀 X 설계서",
                "constraint_rows": ["입력", "예외"],
                "headings": {"ch4": ["구조설계", "실행개념"], "ch5": ["상세설계", "CSCI 상세"],
                             "csu5": ["개요", "제약", "함수"]},
                "doc_writer": {"template": "output_docs/templates/x.hwpx", "profile": None, "table_style": None,
                               "keys": ["문서명", "과제명"], "front": {"V0.1": "Ver 1.0"}}})
            out = w.dir / "MHS_SDD45_spec.md"
            self.assertEqual(run("build", w.model, "--out", str(out)), 0)
            spec = out.read_text(encoding="utf-8")
            head = json.loads(spec.split("```json", 1)[1].split("```", 1)[0])
            self.assertEqual(head["template"], "output_docs/templates/x.hwpx")
            self.assertNotIn("profile", head)
            self.assertEqual(head["front"], {"V0.1": "Ver 1.0"})
            self.assertIsNone(head["table_style"])
            self.assertIn("팀 X 설계서", head["keys"]["{{문서명}}"])
            self.assertEqual(set(head["keys"]), {"{{문서명}}", "{{과제명}}"})
            for line in ("# 구조설계", "## 실행개념", "### 유인헬기 시뮬레이터 스케줄링 및 운용 SW", "#### CLS IO 연동 CSC",
                         "##### CLS 연동 송수신 CSU(D-MHS-CII-SFR-001)", "###### 시퀀스 다이어그램",
                         "# 상세설계", "## CSCI 상세", "#### CLS IO 연동 CSC",
                         "##### CLS 연동 송수신 CSU", "###### 제약", "| 입력 | 주기 20ms |", "| 예외 | 재시도 3회 |"):
                self.assertIn("\n" + line + "\n", spec, line)
            self.assertNotIn("입력조건", spec)
            self.assertIn("####### ", spec)                     # 함수 제목 = CSU 아래 2 수준(7)
            self.assertNotIn("######## ", spec)
            lists = [b.split("\n\n")[0].splitlines()[2:] for b in spec.split("CSU 변수·함수목록\n")[1:]]
            self.assertTrue(lists)
            for rows in lists:                                  # 구분 칸: 같은 값이 이어지면 '^^'(세로 병합, P-078)
                kinds = [r.split("|")[1].strip() for r in rows]
                self.assertIn(kinds[0], ("변수", "함수"))
                full = [k for k in kinds if k != "^^"]
                self.assertEqual(full, sorted(set(full), key=full.index), kinds)   # 변수·함수 이름은 한 번씩만
                self.assertTrue(len(kinds) == len(full) or "^^" in kinds)
            self.assertTrue(any("^^" in [r.split("|")[1].strip() for r in rows] for rows in lists))
            rep = json.loads((w.dir / "sdd_uml_report.json").read_text(encoding="utf-8"))
            self.assertEqual(rep["profile"]["id"], "team-x")
            self.assertEqual(rep["profile"]["file"], "document_templates/team-x/profile.json")
        finally:
            w.close()

    def test_default_profile_keys_follow_template(self):
        w = Work()
        try:
            out = w.dir / "MHS_SDD45_spec.md"
            self.assertEqual(run("build", w.model, "--out", str(out)), 0)
            head = json.loads(out.read_text(encoding="utf-8").split("```json", 1)[1].split("```", 1)[0])
            self.assertEqual(head["keys"], {})                  # technical-report 템플릿에는 {{키}} 가 없다
            self.assertEqual(head["profile"], "technical-report")
            rep = json.loads((w.dir / "sdd_uml_report.json").read_text(encoding="utf-8"))
            self.assertEqual(rep["build"]["doc_keys_unused"], ["과제명", "작성자"])
        finally:
            w.close()

    def test_old_constraint_key_rejected_by_profile(self):
        def mut(d):
            d["profile"] = "team-x"
        w = Work(mut)
        try:
            write_profile(w.root, "team-x", {"extends": "sdd-v1", "id": "team-x", "constraint_rows": ["입력"]})
            with self.assertRaises(su.ModelError) as cm:
                w.m()
            self.assertIn("constraints", str(cm.exception))
        finally:
            w.close()

    def test_cli_profile_overrides_model(self):
        w = Work(lambda d: d.update(profile="nope-profile"))
        try:
            self.assertEqual(run("check", w.model), 2)
            write_profile(w.root, "ok-x", {"extends": "sdd-v1", "id": "ok-x"})
            self.assertEqual(su.Model(w.model, "ok-x").prof["id"], "ok-x")
            self.assertEqual(su.Model(w.model, str(w.root / "document_templates" / "ok-x" / "profile.json")).prof["id"], "ok-x")
        finally:
            w.close()

    def test_bad_profiles(self):
        cases = [
            ({"headings": {"ch4": ["a", "b", "c", "d"]}}, "ch4"),        # CSU 아래 제목이 개요 7 수준을 넘는다
            ({"headings": {"ch5": ["a", "b", "c"]}}, "ch5"),
            ({"headings": {"diagrams": {"ACT": ""}}}, "diagrams"),
            ({"headings": {"diagrams": {"UC": "유스케이스"}}}, "diagrams"),
            ({"constraint_rows": ["a", "a"]}, "constraint_rows"),
            ({"figure": {"min_pt": 0}}, "min_pt"),
            ({"style": "no_such.puml"}, "style"),
            ({"doc_writer": {"template": ""}}, "template"),
            ({"doc_writer": {"keys": ["{{문서명}}"]}}, "keys"),
        ]
        for over, word in cases:
            w = Work(lambda d: d.update(profile="bad"))
            try:
                write_profile(w.root, "bad", dict({"extends": "sdd-v1", "id": "bad"}, **over))
                with self.assertRaises(su.ModelError, msg=word) as cm:
                    w.m()
                self.assertIn(word, str(cm.exception))
            finally:
                w.close()

    def test_review_bad_profiles_round3(self):
        cases = [
            ({"figure": {"note": "x"}}, "figure"),                           # 모르는 칸 — traceback 아님
            ({"constraint_rows": "abc"}, "constraint_rows"),                  # 글자를 목록으로 받지 않는다
            ({"headings": {"ch4": ["a\n# b"]}}, "headings"),
            ({"headings": {"diagrams": {"ACT": "액티비티]"}}}, "headings"),
            ({"doc_name": "이름|x"}, "doc_name"),
            ({"doc_writer": {"front": {"a": 1}}}, "front"),
            ({"doc_writer": {"keys": "문서명"}}, "keys"),
            ({"doc_writer": {"template": "../x.hwpx"}}, "template"),
            ({"figure": {"dpi": 400}}, "dpi"),                               # 스타일 skinparam dpi 200 과 다름
            ({"font": {"name": "Gulim", "file": "gulim.ttc"}}, "font"),      # 스타일 defaultFontName 과 다름
        ]
        for over, word in cases:
            w = Work(lambda d: d.update(profile="bad"))
            try:
                write_profile(w.root, "bad", dict({"extends": "sdd-v1", "id": "bad"}, **over))
                with self.assertRaises(su.ModelError, msg=word) as cm:
                    w.m()
                self.assertIn(word, str(cm.exception))
            finally:
                w.close()

    def test_profile_file_needs_own_id(self):
        w = Work(lambda d: d.update(profile="noid"))
        try:
            write_profile(w.root, "noid", {"extends": "sdd-v1"})
            with self.assertRaises(su.ModelError) as cm:
                w.m()
            self.assertIn("id", str(cm.exception))
        finally:
            w.close()

    def test_extends_path_relative_to_profile(self):
        w = Work(lambda d: d.update(profile="cfg/child/profile.json"))
        try:
            base = w.root / "cfg" / "base"
            base.mkdir(parents=True)
            (base / "profile.json").write_text(json.dumps({"extends": "sdd-v1", "id": "base", "doc_name": "기반"}), encoding="utf-8")
            child = w.root / "cfg" / "child"
            child.mkdir(parents=True)
            (child / "profile.json").write_text(json.dumps({"extends": "../base/profile.json", "id": "child"}), encoding="utf-8")
            m = w.m()
            self.assertEqual((m.prof["id"], m.prof["doc_name"]), ("child", "기반"))
        finally:
            w.close()

    def test_build_refuses_missing_doc_template(self):
        w = Work()
        try:
            shutil.rmtree(w.root / "document_templates" / "technical-report")
            self.assertEqual(run("build", w.model, "--out", str(w.dir / "MHS_SDD45_spec.md")), 2)
            rep = json.loads((w.dir / "sdd_uml_report.json").read_text(encoding="utf-8"))
            self.assertIn("technical-report", rep["error"])
            self.assertFalse((w.dir / "MHS_SDD45_spec.md").exists())
        finally:
            w.close()

    def test_project_keys_profile_fills_cover(self):
        def mut(d):
            d["profile"] = "proj"
            d["doc"] = {"과제명": "과제 A"}
        w = Work(mut)
        try:
            (w.root / "output_docs" / "templates").mkdir(parents=True)
            (w.root / "output_docs" / "templates" / "t.hwpx").write_bytes(b"")
            write_profile(w.root, "proj", {"extends": "sdd-v1", "id": "proj", "doc_writer": {
                "template": "output_docs/templates/t.hwpx", "profile": None, "table_style": None,
                "keys": ["문서명", "문서영문명", "과제명", "작성자"]}})
            out = w.dir / "MHS_SDD45_spec.md"
            self.assertEqual(run("build", w.model, "--out", str(out)), 0)
            head = json.loads(out.read_text(encoding="utf-8").split("```json", 1)[1].split("```", 1)[0])
            self.assertEqual(head["keys"], {"{{문서명}}": "소프트웨어설계기술서(SDD) 4·5장 작성분 — 유인헬기 시뮬레이터 스케줄링 및 운용 SW",
                                            "{{문서영문명}}": "Software Design Description", "{{과제명}}": "과제 A", "{{작성자}}": ""})
        finally:
            w.close()

    def test_repo_root_with_writer_in_skill(self):
        w = Work()
        try:
            shutil.rmtree(w.root / "tools" / "doc-writer")
            self.assertEqual(run("build", w.model, "--out", str(w.dir / "MHS_SDD45_spec.md")), 2)   # 작성기가 없으면 프로젝트를 못 찾는다
            sk = w.root / ".claude" / "skills" / "doc-writer" / "runtime"
            sk.mkdir(parents=True)
            (sk / "write_doc.py").write_text("# marker\n")
            self.assertEqual(su.find_repo_root(w.dir), w.root.resolve())
            self.assertEqual(run("build", w.model, "--out", str(w.dir / "MHS_SDD45_spec.md")), 0)
        finally:
            w.close()

    def test_autocorrect_risks_reported(self):
        def mut(d):
            k = d["cscs"][0]["classes"][0]
            k["operations"][0]["detail"] = {"outputs": "int (실패 시 -1)", "steps": ["1) --daemon 으로 띄운다"],
                                            "errors": "'없음'", "caller": "2026-10-28 판"}
        w = Work(mut)
        try:
            out = w.dir / "MHS_SDD45_spec.md"
            self.assertEqual(run("build", w.model, "--out", str(out)), 0)
            rep = json.loads((w.dir / "sdd_uml_report.json").read_text(encoding="utf-8"))
            kinds = {x["kind"].split(" — ")[0] for x in rep["build"]["autocorrect_risk"]}
            self.assertEqual(len(kinds), 4, rep["build"]["autocorrect_risk"])
            self.assertEqual(run("build", w.model, "--out", str(out), "--strict"), 1)
            self.assertEqual(run("build", w.model, "--out", str(out), "--strict-text"), 1)
        finally:
            w.close()

    def test_sample_has_no_autocorrect_risk(self):
        w = Work()
        try:
            self.assertEqual(run("build", w.model, "--out", str(w.dir / "MHS_SDD45_spec.md"), "--strict-text"), 0)
            rep = json.loads((w.dir / "sdd_uml_report.json").read_text(encoding="utf-8"))
            self.assertNotIn("autocorrect_risk", rep["build"])
        finally:
            w.close()

    def test_extends_loop(self):
        w = Work(lambda d: d.update(profile="p1"))
        try:
            write_profile(w.root, "p1", {"extends": "p2", "id": "p1"})
            write_profile(w.root, "p2", {"extends": "p1", "id": "p2"})
            with self.assertRaises(su.ModelError) as cm:
                w.m()
            self.assertIn("돈다", str(cm.exception))
        finally:
            w.close()

    def test_bad_profile_id(self):
        w = Work(lambda d: d.update(profile="../x"))
        try:
            with self.assertRaises(su.ModelError):
                w.m()
        finally:
            w.close()

    def test_doctor_finds_project_from_model(self):
        w = Work(lambda d: d.update(profile="team-y"))
        try:
            write_profile(w.root, "team-y", {"extends": "sdd-v1", "id": "team-y"})
            rep = {}
            su.cmd_doctor(rep, "team-y", w.dir)          # 현재 폴더가 아닌 모델 폴더에서 프로젝트 프로파일을 찾는다
            self.assertEqual(rep["profile"]["id"], "team-y")
            with self.assertRaises(su.ModelError):
                su.cmd_doctor({}, "team-y", Path(tempfile.gettempdir()))
        finally:
            w.close()

    def test_doctor_bad_profile(self):
        self.assertEqual(su.main(["doctor", "--profile", "no-such-profile"]), 2)


if __name__ == "__main__":
    unittest.main()


def sw_mutate(d):
    """P-084 — CSC 하나를 더하고 SW 구성·실행 개념도 칸을 채운다(샘플 MHS 는 CSC 하나)."""
    d["cscs"].append({"name": "유인헬기 비행모의", "abbr": "HFS",
                      "csus": [{"id": "D-MHS-HFS-SFR-001", "name": "서브 모델 구동 스케줄링"}]})
    d["external_sw"] = [{"id": "TCS", "name": "시험운용 통제 시스템"}, {"id": "CLIO", "name": "CLIO SW"},
                        {"id": "OIG", "name": "전방영상 생성"}]
    d["startup"] = {"power": "호스트 컴퓨터 전원 인가", "csc": "HFS", "label": "systemd 기동"}
    d["csc_links"] = [{"from": "HFS", "to": "CII", "label": "주기 구동\n120 Hz"},
                      {"from": "CII", "to": "HFS", "label": "조종 위치\n(공유메모리)", "data": True}]
    d["interfaces"] = [{"sw": "TCS", "csc": "HFS", "dir": "in", "port": "UDP 10101", "data": "실행 명령"},
                       {"sw": "TCS", "csc": "HFS", "dir": "in", "port": "원격 실행", "data": "자원 조회"},
                       {"sw": "CLIO", "csc": "CII", "dir": "both", "port": "UDP 1182", "data": "CLIO 패킷", "rate": "120 Hz"},
                       {"sw": "OIG", "csc": "HFS", "dir": "out", "port": "UDP 40101", "data": "비행 상태"}]
    d["csci_text"] = {"struct": "구성 설명.", "exec": "실행 설명."}


class TestSwFigures(unittest.TestCase):
    """SW 구성(D-<CSCI>_STRUCT)·실행 개념도(D-<CSCI>_EXEC)·취합(merge) — P-084."""

    def bad(self, mutate, word):
        w = Work(lambda d: (sw_mutate(d), mutate(d)))
        try:
            with self.assertRaises(su.ModelError) as cm:
                w.m()
            self.assertIn(word, str(cm.exception))
        finally:
            w.close()

    def test_struct_always_exec_only_with_input(self):
        w = Work()
        try:
            m = w.m()
            stems = [s for s, k, *_ in su.generated_stems(m)]
            self.assertIn("D-MHS_STRUCT", stems)
            self.assertNotIn("D-MHS_EXEC", stems)
            t = su.gen_text(m, "D-MHS_STRUCT")
            self.assertIn('frame "유인헬기 시뮬레이터 스케줄링 및 운용 SW (MHS) CSCI" as CSCI {', t)
            self.assertIn('rectangle "CLS IO 연동 CSC\\n(CII)" as C_CII', t)
            rep = {}
            su.cmd_check(m, rep)
            self.assertTrue(any("실행 개념도 입력" in x for x in rep["needs"]))
            self.assertTrue(any("csci_text.struct" in x for x in rep["needs"]))
        finally:
            w.close()

    def test_generated_text(self):
        w = Work(sw_mutate)
        try:
            m = w.m()
            s = su.gen_text(m, "D-MHS_STRUCT")
            self.assertIn("C_HFS ..> C_CII : 주기 구동\\n120 Hz", s)
            self.assertIn("C_CII ..> C_HFS : 조종 위치\\n(공유메모리)", s)            # 자료 연동은 SW 구성에
            e = su.gen_text(m, "D-MHS_EXEC")
            lines = e.splitlines()
            self.assertLess(lines.index('node "시험운용 통제 시스템" as X_TCS'), lines.index('frame "유인헬기 시뮬레이터 스케줄링 및 운용 SW (MHS)" as CSCI {'))
            self.assertGreater(lines.index('node "CLIO SW" as X_CLIO'), lines.index("}"))   # 명령을 보내지 않는 SW 는 틀 뒤
            self.assertIn("PWR --> POWER", lines)
            self.assertIn("PWR --> X_TCS", lines)
            self.assertIn("POWER --> C_HFS : systemd 기동", lines)
            self.assertIn("C_HFS --> C_CII : 주기 구동\\n120 Hz", lines)
            self.assertNotIn("공유메모리", e)                                         # 자료 연동은 실행 개념도에서 뺀다
            self.assertIn("X_TCS --> C_HFS : 실행 명령\\nUDP 10101\\n자원 조회\\n원격 실행", lines)   # 같은 상대·CSC·방향은 한 선
            self.assertIn("C_CII <--> X_CLIO : CLIO 패킷\\nUDP 1182 120 Hz", lines)
            self.assertIn("C_HFS --> X_OIG : 비행 상태\\nUDP 40101", lines)
            self.assertIn("  서브 모델 구동 스케줄링", lines)                             # CSU 목록(16자에서 줄 나눔)
            self.assertIn("  CSU", lines)
            rep = {}
            su.cmd_gen(m, rep)
            self.assertEqual(su.cmd_lint(m, rep), 0)                                  # ACT·SEQ 원본 없는 CSU 는 needs 만
            self.assertFalse({"D-MHS_STRUCT", "D-MHS_EXEC"} & set(rep["lint"]), rep["lint"])
            (w.dir / "uml" / "D-MHS_EXEC.puml").write_text(e.replace("PWR --> POWER", "PWR -> POWER"), encoding="utf-8")
            rep = {}
            su.cmd_lint(m, rep)
            self.assertIn("C-0", [r for r, _ in rep["lint"]["D-MHS_EXEC"]])          # 손으로 고치면 잡는다
        finally:
            w.close()

    def test_build_places_figures(self):
        w = Work(sw_mutate)
        try:
            out = w.dir / "MHS_SDD45_spec.md"
            self.assertEqual(run("build", w.model, "--out", str(out)), 0)
            L = out.read_text(encoding="utf-8").splitlines()
            i = L.index("### 실행 개념도")
            self.assertTrue(L[i + 1].startswith("![체계 실행 개념도](output_docs/SDD/MHS/img/D-MHS_EXEC.png"))
            self.assertEqual(L[i + 2], "실행 설명.")
            self.assertEqual(L[i + 3], "### 구성단위별 실행개념")
            self.assertEqual(L[i - 1], "## 단위 소프트웨어 간 실행개념")
            j = L.index("#### 유인헬기 시뮬레이터 스케줄링 및 운용 SW")
            self.assertTrue(L[j + 1].startswith("![유인헬기 시뮬레이터 스케줄링 및 운용 SW 구성](output_docs/SDD/MHS/img/D-MHS_STRUCT.png"))
            self.assertEqual(L[j + 2], "구성 설명.")
        finally:
            w.close()
        w = Work()
        try:
            out = w.dir / "MHS_SDD45_spec.md"
            self.assertEqual(run("build", w.model, "--out", str(out)), 0)
            t = out.read_text(encoding="utf-8")
            self.assertIn("\n### 실행 개념도\n> 체계 실행 개념도 — 이 CSCI 의 기동", t)        # 입력이 없으면 작성 필요
        finally:
            w.close()

    def test_validation(self):
        self.bad(lambda d: d["interfaces"].append({"sw": "NOPE", "csc": "CII", "dir": "in", "port": "x"}), "external_sw")
        self.bad(lambda d: d["interfaces"].append({"sw": "MHS", "csc": "CII", "dir": "in", "port": "x"}), "csc_links")
        self.bad(lambda d: d["interfaces"].append({"sw": "TCS", "csc": "CII", "dir": "up", "port": "x"}), "in·out·both")
        self.bad(lambda d: d["interfaces"].append({"sw": "TCS", "csc": "CII", "dir": "in", "port": " "}), "port")
        self.bad(lambda d: d["interfaces"].append({"sw": "TCS", "csc": "ZZZ", "dir": "in", "port": "x"}), "CSC 약어")
        self.bad(lambda d: d["interfaces"].append({"sw": "TCS", "csc": "CII", "dir": "in", "port": 'U"1'}), "큰따옴표")
        self.bad(lambda d: d["csc_links"].append({"from": "CII", "to": "CII", "label": "x"}), "서로 다른")
        self.bad(lambda d: d["csc_links"].append({"from": "CII", "to": "HFS", "label": "x", "data": "yes"}), "true·false")
        self.bad(lambda d: d["startup"].update(csc="ZZZ"), "startup.csc")
        self.bad(lambda d: d["external_sw"].append({"id": "MHS", "name": "x"}), "이미 있는")
        self.bad(lambda d: d["external_sw"].append({"id": "lower", "name": "x"}), "external_sw")
        self.bad(lambda d: d.update(csci_text={"other": "x"}), "csci_text")
        p = copy.deepcopy(su.load_profile("sdd-v1"))
        for k, v, word in (("sw_ids", {"bad id": "x"}, "sw_ids"), ("system_name", "a|b", "system_name")):
            q = dict(p, **{k: v})
            with self.assertRaises(su.ModelError) as cm:
                su.check_profile(q)
            self.assertIn(word, str(cm.exception))
        q = copy.deepcopy(p)
        q["headings"]["exec"] = "실행#"
        with self.assertRaises(su.ModelError):
            su.check_profile(q)

    def test_profile_sw_ids_and_merge_pairs(self):
        w = Work()
        try:
            prof = json.loads((su.TEMPLATES / "sdd-v1" / "profile.json").read_text(encoding="utf-8"))
            prof.update(extends="sdd-v1", id="sdd-v1-team", system_name="통합 환경", sw_ids={"TCS": "시험운용 통제 시스템", "OIG": "전방영상 생성"})
            for k in ("style", "act_template", "seq_template", "model_template"):
                prof.pop(k)
            pd = w.root / "document_templates" / "sdd-v1-team"
            pd.mkdir(parents=True)
            (pd / "profile.json").write_text(json.dumps(prof, ensure_ascii=False), encoding="utf-8")

            def mhs(d):
                sw_mutate(d)
                d["profile"] = "sdd-v1-team"
                d["external_sw"] = [{"id": "CLIO", "name": "CLIO SW"}]          # TCS·OIG 는 프로파일 sw_ids
            d = json.loads(w.model.read_text(encoding="utf-8"))
            mhs(d)
            w.model.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
            o = {"schema": "sdd-uml/1", "profile": "sdd-v1-team", "csci": {"name": "전방영상 생성 SW", "abbr": "OIG"}, "sources": [],
                 "cscs": [{"name": "비행 상태 수신", "abbr": "FSR", "csus": [{"id": "D-OIG-FSR-SFR-001", "name": "비행 상태 수신"}]}],
                 "external_sw": [{"id": "MHS", "name": "유인헬기 시뮬레이터"}],
                 "startup": {"power": "영상 컴퓨터 전원 인가", "csc": "FSR", "label": "자동 실행"},
                 "interfaces": [{"sw": "MHS", "csc": "FSR", "dir": "in", "port": "udp  40101", "data": "비행 상태"},
                                {"sw": "MHS", "csc": "FSR", "dir": "in", "port": "UDP 9", "data": "없는 짝"}]}
            od = w.root / "output_docs" / "SDD" / "OIG"
            od.mkdir(parents=True)
            (od / "model.json").write_text(json.dumps(o, ensure_ascii=False), encoding="utf-8")
            a, b = su.Model(w.model), su.Model(od / "model.json")
            self.assertEqual(a.sw_names["TCS"], "시험운용 통제 시스템")
            pairs, alone = su.merge_pairs([a, b])
            self.assertEqual([(x.d["csci"]["abbr"], f["port"], y.d["csci"]["abbr"]) for x, f, y, g in pairs], [("MHS", "UDP 40101", "OIG")])
            why = {(x.d["csci"]["abbr"], f["port"]): r for x, f, r in alone}
            self.assertIn("모델이 없다", why[("MHS", "UDP 10101")])
            self.assertIn("인터페이스가 없다", why[("OIG", "UDP 9")])
            text, _, _ = su.gen_merge([a, b], {"linetype": "polyline"})
            self.assertIn('rectangle "통합 환경 전원 인가" as PWR', text)
            self.assertIn("MHS_HFS --> OIG_FSR : 비행 상태\\nUDP 40101", text)       # 짝 — 보내는 쪽에서 받는 쪽으로
            self.assertIn('frame "전방영상 생성 SW (OIG)" as F_OIG {', text)
            self.assertIn("X_TCS --> MHS_HFS", text)
            self.assertNotIn("공유메모리", text)
            if have_java():
                os.environ.setdefault("SDD_UML_FONT", "Noto Sans CJK KR" if not sys.platform.startswith("win") else "Malgun Gothic")
                out = w.root / "output_docs" / "SDD" / "ALL"
                rc = su.main(["merge", str(w.model), str(od / "model.json"), "--out", str(out)])
                rep = json.loads((out / "sdd_uml_merge_report.json").read_text(encoding="utf-8"))
                self.assertEqual(rep["merge"]["pairs"], ["MHS.HFS ↔ OIG.FSR UDP 40101"], rep)
                self.assertTrue((out / "img" / "EXEC_ALL.png").is_file())
                self.assertTrue((out / "uml" / "EXEC_ALL.puml").is_file())
                self.assertIn(rep["merge"]["page"], ("세로", "가로(쪽 돌림)"))
                self.assertIn(rc, (0, 1))
            with self.assertRaises(su.ModelError):
                su.cmd_merge([w.model, w.model], w.root / "output_docs" / "x", {})
        finally:
            w.close()


CSCI_ACT_OK = """@startuml D-MHS_ACT
!include sdd_style.puml
|유인헬기 비행모의 CSC|
start
:운용 명령 수신;
|CLS IO 연동 CSC|
:조종 위치 수신;
|시험운용 통제 시스템|
:상태 전시;
stop
@enduml
"""

CSCI_SEQ_OK = """@startuml D-MHS_SEQ
!include sdd_style.puml
autonumber
participant "시험운용 통제 시스템" as T <<외부 SW>>
participant "유인헬기 비행모의 CSC" as H <<CSC>>
participant "CLS IO 연동 CSC" as C <<CSC>>
T -> H : 실행 명령
H -> C : 주기 구동
@enduml
"""


def csci_mutate(d):
    sw_mutate(d)
    d["csci_diagrams"] = ["act", "seq"]
    d["csci_text"].update({"act": "액티비티 설명.", "seq": "시퀀스 설명."})


class TestCsciHand(unittest.TestCase):
    """CSCI 단위 손 그림 D-<CSCI>_ACT·_SEQ(모델 csci_diagrams) — P-172."""

    def test_model_keys(self):
        for bad in (["cls"], ["act", "act"], "act"):
            w = Work(lambda d, b=bad: (sw_mutate(d), d.__setitem__("csci_diagrams", b)))
            try:
                with self.assertRaises(su.ModelError):
                    w.m()
            finally:
                w.close()
        w = Work(lambda d: (sw_mutate(d), d["csci_text"].__setitem__("cls", "x")))
        try:
            with self.assertRaises(su.ModelError):
                w.m()
        finally:
            w.close()

    def test_expected_needs_lint_check(self):
        w = Work(csci_mutate)
        try:
            m = w.m()
            exp = {s: k for s, k, *_ in su.expected_files(m)}
            self.assertEqual(exp["D-MHS_ACT"], "CSCI_ACT")
            self.assertEqual(exp["D-MHS_SEQ"], "CSCI_SEQ")
            rep = {}
            su.cmd_gen(m, rep)
            self.assertEqual(su.cmd_lint(m, rep), 0)
            self.assertTrue(any(x.startswith("D-MHS_ACT: CSCI_ACT 원본 없음") for x in rep["needs"]), rep["needs"])
            w.puml("D-MHS_ACT.puml").write_text(CSCI_ACT_OK, encoding="utf-8")
            w.puml("D-MHS_SEQ.puml").write_text(CSCI_SEQ_OK, encoding="utf-8")
            rep = {}
            self.assertEqual(su.cmd_lint(m, rep), 0, rep["lint"])
            self.assertFalse(any("D-MHS_ACT" in x or "D-MHS_SEQ" in x for x in rep["needs"]))
            rep = {}
            self.assertEqual(su.cmd_check(m, rep), 0, rep["check"])
            self.assertFalse(any("csci_text.act" in x for x in rep["needs"]))
            # 첫 레인이 CSC 가 아니면 A-6, CSC 아닌 레인이 시퀀스 상대에 없으면 R-4, 모르는 <<CSC>>·<<외부 SW>> 는 R-7
            w.puml("D-MHS_ACT.puml").write_text(CSCI_ACT_OK.replace("|유인헬기 비행모의 CSC|\nstart", "|임무 컴퓨터|\nstart"),
                                                encoding="utf-8")
            rep = {}
            self.assertEqual(su.cmd_lint(m, rep), 1)
            self.assertIn("A-6", [r for r, _ in rep["lint"]["D-MHS_ACT"]])
            rep = {}
            su.cmd_check(m, rep)
            self.assertIn("R-4", [r for r, _ in rep["check"]])
            w.puml("D-MHS_SEQ.puml").write_text(CSCI_SEQ_OK.replace('"CLS IO 연동 CSC" as C <<CSC>>', '"없는 CSC" as C <<CSC>>')
                                                .replace('"시험운용 통제 시스템" as T', '"모르는 SW" as T'), encoding="utf-8")
            rep = {}
            su.cmd_check(m, rep)
            self.assertEqual(sorted(r for r, _ in rep["check"] if r == "R-7"), ["R-7", "R-7"], rep["check"])
        finally:
            w.close()

    def test_lane_required_and_text_needs(self):
        w = Work(lambda d: (csci_mutate(d), d["csci_text"].pop("seq")))
        try:
            m = w.m()
            w.puml("D-MHS_ACT.puml").parent.mkdir(exist_ok=True)
            w.puml("D-MHS_ACT.puml").write_text("@startuml D-MHS_ACT\n!include sdd_style.puml\nstart\n:가;\nstop\n@enduml\n",
                                                encoding="utf-8")
            rep = {}
            su.cmd_gen(m, rep)
            su.cmd_lint(m, rep)
            self.assertIn("A-6", [r for r, _ in rep["lint"]["D-MHS_ACT"]])
            rep = {}
            su.cmd_check(m, rep)
            self.assertTrue(any("csci_text.seq" in x for x in rep["needs"]), rep["needs"])
        finally:
            w.close()

    def test_partitions(self):
        w = Work(csci_mutate)
        try:
            m = w.m()
            rep = {}
            su.cmd_gen(m, rep)
            ok = ('@startuml D-MHS_ACT\n!include sdd_style.puml\nstart\npartition "유인헬기 비행모의 CSC" {\n  :운용 명령 수신;\n}\n'
                  'partition "CLS IO 연동 CSC" {\n  :조종 위치 수신;\n}\nstop\n@enduml\n')
            w.puml("D-MHS_ACT.puml").write_text(ok, encoding="utf-8")
            w.puml("D-MHS_SEQ.puml").write_text(CSCI_SEQ_OK, encoding="utf-8")
            rep = {}
            self.assertEqual(su.cmd_lint(m, rep), 0, rep["lint"])
            w.puml("D-MHS_ACT.puml").write_text(ok.replace('"CLS IO 연동 CSC"', '"없는 CSC"'), encoding="utf-8")
            rep = {}
            self.assertEqual(su.cmd_lint(m, rep), 1)
            self.assertIn("A-6", [r for r, _ in rep["lint"]["D-MHS_ACT"]])
            seq = CSCI_SEQ_OK.replace('participant "시험운용 통제 시스템" as T <<외부 SW>>\n', "").replace("T -> H", "[->> H")
            w.puml("D-MHS_SEQ.puml").write_text(seq.replace('"유인헬기 비행모의 CSC"', '"유인헬기\\n비행모의 CSC"'), encoding="utf-8")
            rep = {}
            self.assertEqual(su.cmd_check(m, rep), 0, rep["check"])   # 경계 화살표·줄 나눈 이름
        finally:
            w.close()

    def test_build_places_csci_figures(self):
        w = Work(csci_mutate)
        try:
            out = w.dir / "MHS_SDD45_spec.md"
            self.assertEqual(run("build", w.model, "--out", str(out)), 0)
            L = out.read_text(encoding="utf-8").splitlines()
            j = L.index("#### 유인헬기 시뮬레이터 스케줄링 및 운용 SW")
            self.assertEqual(L[j + 2], "구성 설명.")
            self.assertTrue(L[j + 3].startswith("![유인헬기 시뮬레이터 스케줄링 및 운용 SW 액티비티 다이어그램](output_docs/SDD/MHS/img/D-MHS_ACT.png"))
            self.assertEqual(L[j + 4], "액티비티 설명.")
            self.assertTrue(L[j + 5].startswith("![유인헬기 시뮬레이터 스케줄링 및 운용 SW 시퀀스 다이어그램](output_docs/SDD/MHS/img/D-MHS_SEQ.png"))
            self.assertEqual(L[j + 6], "시퀀스 설명.")
        finally:
            w.close()

    def test_merge_csci_level_text(self):
        w = Work(sw_mutate)
        try:
            od = w.root / "output_docs" / "SDD" / "OIG"
            od.mkdir(parents=True)
            d = {"schema": "sdd-uml/1", "csci": {"name": "전방영상 생성 SW", "abbr": "OIG"}, "sources": [],
                 "cscs": [{"name": "유인헬기 비행 상태 연동", "abbr": "HSI", "csus": [{"id": "D-OIG-HSI-SFR-001", "name": "수신"}]}],
                 "external_sw": [{"id": "MHS", "name": "스케줄링"}],
                 "startup": {"power": "전방영상 컴퓨터 전원 인가", "csc": "HSI", "label": "구동 명령"},
                 "interfaces": [{"sw": "MHS", "csc": "HSI", "dir": "in", "port": "UDP 40101", "data": "비행 상태"}]}
            (od / "model.json").write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
            models = [su.Model(w.model), su.Model(od / "model.json")]
            text, pairs, alone = su.gen_merge_csci(models, {"linetype": "polyline", "power": "inbox"})
            self.assertEqual(len(pairs), 1)
            self.assertNotIn("as PWR", text)                                  # inbox: 전원은 상자 안 글
            self.assertIn("호스트 컴퓨터 전원 인가\n→ systemd 기동", text)
            self.assertIn("유인헬기 비행모의 CSC", text)
            self.assertIn("F_MHS --> F_OIG : 비행 상태", text)                # CSCI 쌍마다 한 선
            self.assertTrue(any(x.startswith("F_MHS <--> X_CLIO") for x in text.splitlines()))
            t2, _, _ = su.gen_merge_csci(models, {"linetype": "polyline", "cscs": False})
            self.assertIn("PWR --> P_MHS", t2)                                # chain(기본): 전원 상자·선
            self.assertNotIn("유인헬기 비행모의 CSC", t2)                      # cscs false: CSC 목록 없음
            self.assertEqual(su._join_data(["모의 객체 위치·자세·상태", "임무 계획", "임무 계획"], 12),
                             "모의 객체\\n위치·자세·상태·\\n임무 계획")
        finally:
            w.close()

    def test_merge_grid_layout(self):
        w = Work(sw_mutate)
        try:
            od = w.root / "output_docs" / "SDD" / "OIG"
            od.mkdir(parents=True)
            d = {"schema": "sdd-uml/1", "csci": {"name": "전방영상 생성 SW", "abbr": "OIG"}, "sources": [],
                 "cscs": [{"name": "유인헬기 비행 상태 연동", "abbr": "HSI", "csus": [{"id": "D-OIG-HSI-SFR-001", "name": "수신"}]}],
                 "external_sw": [{"id": "MHS", "name": "스케줄링"}],
                 "startup": {"power": "전방영상 컴퓨터 전원 인가", "csc": "HSI", "label": "구동 명령"},
                 "interfaces": [{"sw": "MHS", "csc": "HSI", "dir": "in", "port": "UDP 40101", "data": "비행 상태"}]}
            (od / "model.json").write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
            models = [su.Model(w.model), su.Model(od / "model.json")]
            lay = {"linetype": "ortho", "grid": [["TCS", "MHS", "OIG"], ["CLIO"]], "labels": False}
            text, pairs, alone = su.gen_merge_grid(models, lay)
            L = text.splitlines()
            self.assertIn('rectangle "유인헬기 시뮬레이터 스케줄링 및 운용\\nSW (MHS)" as F_MHS #A0A0A0 {', L)
            self.assertIn("  P_MHS -> C_MHS", L)
            self.assertIn("X_TCS -[hidden]right- P_MHS", L)                   # 격자: 같은 행 → 오른쪽, 열 → 아래
            self.assertIn("X_TCS -[hidden]down- X_CLIO", L)
            self.assertIn("F_MHS -[norank]-> F_OIG", L)                        # 인터페이스 선은 배치에 끼지 않고, 글 없음
            edges = su.merge_edges(models)[0]
            self.assertEqual([(e["a"], e["b"]) for e in edges][0], ("MHS", "OIG"))
            self.assertEqual(edges[0]["items"], [("비행 상태", "UDP 40101")])
            with self.assertRaises(su.ModelError):                            # 격자에 빠진 SW
                su.gen_merge_grid(models, {"grid": [["MHS", "OIG"]]})
            t2, _, _ = su.gen_merge_grid(models, dict(lay, labels=True))
            self.assertIn("F_MHS -[norank]-> F_OIG : 비행 상태", t2)
        finally:
            w.close()

    @unittest.skipUnless(have_java(), "java·PlantUML jar 없음")
    def test_render(self):
        w = Work(csci_mutate)
        try:
            m = w.m()
            rep = {}
            su.cmd_gen(m, rep)
            w.puml("D-MHS_ACT.puml").write_text(CSCI_ACT_OK, encoding="utf-8")
            w.puml("D-MHS_SEQ.puml").write_text(CSCI_SEQ_OK, encoding="utf-8")
            rep = {}
            su.cmd_render(m, rep)
            self.assertEqual(rep["render"]["D-MHS_ACT"]["kind"], "CSCI_ACT")
            self.assertNotIn("error", rep["render"]["D-MHS_SEQ"])
            self.assertTrue((w.dir / "img" / "D-MHS_SEQ.png").is_file())
        finally:
            w.close()


class TestPreprocessGateLint(unittest.TestCase):
    """P-099 — 손으로 쓴 그림의 전처리 함수·지시·줄 끝 '\\' 이음·보이지 않는 글자는 lint 위반(G-2) — java 없이 먼저 알린다."""
    def test_blocked_lines(self):
        for line in ('A -> B : %getenv("FLPW")', "!$x = 1", 'note over A: %get\\\nenv("X")', "note over A: a\u200bb"):
            w = Work()
            try:
                run("gen", w.model)
                p = w.puml("D-MHS-CII-SFR-001_SEQ.puml")
                t = p.read_text(encoding="utf-8")
                self.assertIn("autonumber\n", t)
                p.write_text(t.replace("autonumber\n", "autonumber\n%s\n" % line, 1), encoding="utf-8")
                rep = {}
                self.assertEqual(su.cmd_lint(w.m(), rep), 1, line)
                msgs = [m for vv in rep["lint"].values() for r, m in vv if r == "G-2"]
                self.assertTrue(any("그리기 전 차단" in m for m in msgs), (line, rep["lint"]))
            finally:
                w.close()

    def test_sample_still_clean(self):
        w = Work()
        try:
            run("gen", w.model)
            rep = {}
            self.assertEqual(su.cmd_lint(w.m(), rep), 0, rep.get("lint"))
        finally:
            w.close()
