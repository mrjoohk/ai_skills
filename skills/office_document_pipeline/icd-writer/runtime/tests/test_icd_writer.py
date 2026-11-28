# -*- coding: utf-8 -*-
"""icd-writer runtime 시험 — java·한/글 없이 도는 것이 기본(그리기 시험은 java 가 있을 때만).

    python -m unittest discover -s <skills>/icd-writer/runtime/tests -v

icd_render_check 는 같은 skills 폴더의 sdd-uml 스킬(그리기 엔진·lint)을 쓴다 — 없으면 이 시험 파일 전체를 건너뛴다.
"""
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUNTIME = HERE.parent
SKILL = RUNTIME.parent
CANON = SKILL / "templates" / "icd-v1" / "uml"
sys.path.insert(0, str(RUNTIME))
HAS_SDD = (SKILL.parent / "sdd-uml" / "runtime" / "sdd_uml.py").is_file()
if HAS_SDD:
    import icd_render_check as IC   # noqa: E402
import icd_spec_sizes as SS        # noqa: E402


def run_main(fn, argv):
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = fn(argv)
    return rc, buf.getvalue()


@unittest.skipUnless(HAS_SDD, "같은 skills 폴더에 sdd-uml 이 없다")
class TestRules(unittest.TestCase):
    def test_style_fingerprint(self):
        raw = (CANON / "icd_style.puml").read_bytes().replace(b"\r\n", b"\n")
        self.assertEqual(hashlib.sha256(raw).hexdigest(), IC.STYLE_SHA["icd_style.puml"])   # 스타일을 고치면 STYLE_SHA 도

    def test_names(self):
        self.assertEqual(IC.kind_of("ICD-MHS_CTX_EXT_1"), "CTX")
        self.assertEqual(IC.kind_of("IE-0270_SEQ_2"), "SEQ")
        self.assertEqual(IC.kind_of("II-0010_STATE"), "STATE")
        self.assertEqual(IC.kind_of("ICD-MHS_NET"), "NET")
        self.assertIsNone(IC.kind_of("IE-0270_FOO"))
        for kind, stem in (("CTX", "ICD-MHS_CTX_INT"), ("NET", "ICD-MHS_NET"), ("SEQ", "IE-0270_SEQ_1"),
                           ("SEQ", "IE-MHS-CII-ALE-0270_SEQ"), ("SEQ", "IE-MHS-N01_SEQ"), ("STATE", "II-0010_STATE")):
            with self.subTest(stem=stem):
                self.assertTrue(IC.NAME_RX[kind].match(stem))
        self.assertFalse(IC.NAME_RX["CTX"].match("ICD-MHS_CTX"))           # _EXT·_INT 필수
        self.assertEqual(IC.bad_step("IE-0275_SEQ"), ["IE-0275"])          # 번호는 10 단위
        self.assertEqual(IC.bad_step("IE-MHS-N01_SEQ IE-0270"), [])        # 임시 번호는 건너뛴다

    def test_ctx_label_is_full_id_only(self):
        """F-3: 라벨은 메시지마다 한 줄 전체 ID 만(메시지명 없음). CR-12: 식별자만 꼴 상자('UCC'·'MIT\\n(UAS)')와 예전 꼴('…(UCC)') 둘 다 받는다."""
        head = '@startuml ICD-UAS_CTX_EXT\n!include icd_style.puml\nrectangle "UAS" as EQ {\n  rectangle "UCC" as n_UCC\n}\n'

        def lint(boxes, arrow):
            text = head + boxes + arrow + "\n@enduml\n"
            return [c for c, _ in IC.lint_puml("ICD-UAS_CTX_EXT", "CTX", text, False)]
        ok = 'n_UCC -down-> n_ACS : IE-UAS-UCC-ACS-0100\\nIE-UAS-UCC-ACS-0110'
        self.assertEqual(lint('rectangle "ACS" as n_ACS\n', ok), [])
        self.assertEqual(lint('rectangle "공중통제모의기\\n(ACS)" as n_ACS\n', ok), [])           # 예전 상자 꼴
        self.assertIn("F-3", lint('rectangle "ACS" as n_ACS\n', 'n_UCC -down-> n_ACS : IE-UAS-UCC-ACS-0100 VSM 권한 응답'))
        self.assertIn("CR-12", lint('rectangle "GCS" as n_ACS\n', ok))                          # 종료지 구분자가 상자와 다름

    def test_templates_lint_clean(self):
        for f in sorted(CANON.glob("IFC_*.puml")):
            with self.subTest(f=f.name):
                text = f.read_text(encoding="utf-8")
                self.assertEqual(IC.lint_puml(f.stem, IC.kind_of(f.stem), text, True), [])
                self.assertEqual(IC.render_block(f.stem, text), [])

    def test_render_block(self):
        base = (CANON / "IFC_SEQ.puml").read_text(encoding="utf-8")
        cases = {
            "getenv": (base.replace("@enduml", 'P1 ->> P2 : %getenv("FLPW") (IE-0270)\n@enduml'), "G-2"),
            "load_json": (base.replace("@enduml", '!$d = %load_json("C:/a.json")\n@enduml'), "G-1"),
            "define": (base.replace("autonumber", "!define X Y\nautonumber"), "G-1"),
            "include": (base.replace("autonumber", "!include C:/secret.txt\nautonumber"), "G-1"),
            "img": (base.replace("@enduml", "P1 -> P2 : <img:C:/x.png>\n@enduml"), "G-2"),
            "first": (base.replace("@startuml IFC_SEQ", "@startuml OTHER"), "G-1"),
            "two": (base + "\n@startuml B\n@enduml", "G-1"),
            # 검토 실증: 줄 끝 '\' 로 토큰을 나누면 PlantUML 이 이어 붙여 %getenv 를 실행한다
            "split_func": (base.replace("@enduml", 'note over P1: SECRET IS %getenv\\\n("ICDREVIEW_SECRET")\n@enduml'), "G-1"),
            "split_img": (base.replace("@enduml", "P1 -> P2 : <im\\\ng:C:/x.png>\n@enduml"), "G-1"),
            "bom_line": (base.replace("@enduml", "\ufeff!include C:/secret.txt\n@enduml"), "G-2"),
            "zero_width": (base.replace("@enduml", "P1 -> P2 : a\u200bb\n@enduml"), "G-2"),
            "comment_func": (base.replace("@enduml", "' %getenv(\"X\")\n@enduml"), "G-2"),     # 주석 안도 막는다(보수적)
        }
        for name, (text, rule) in cases.items():
            with self.subTest(name=name):
                v = IC.render_block("IFC_SEQ", text)
                self.assertTrue(v, name)
                self.assertIn(rule, [x[0] for x in v])
        ok = base.replace("@enduml", "' 주석\nP1 -> P2 : 사용률 50%(평균)\\n줄바꿈\n@enduml")
        self.assertEqual(IC.render_block("IFC_SEQ", ok), [])

    def test_mm_text(self):
        self.assertEqual(IC.mm_text(150.0), "150")
        self.assertEqual(IC.mm_text(140.34), "140.3")


@unittest.skipUnless(HAS_SDD, "같은 skills 폴더에 sdd-uml 이 없다")
class TestMainWithoutJava(unittest.TestCase):
    """그리지 않는 그림(PKT·차단)만 있는 폴더 — java 없이 돈다(--draft: 환경 문제는 초안으로만 남긴다)."""
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="icd_t_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.uml = self.tmp / "ICD" / "X" / "uml"
        self.uml.mkdir(parents=True)

    def test_pkt_and_blocked_are_not_drawn(self):
        if not IC.B.jar_path().is_file():
            self.skipTest("PlantUML jar 가 없다")
        (self.uml / "IE-0300_PKT_1.puml").write_text("@startuml IE-0300_PKT_1\n!include icd_style.puml\n@enduml\n", encoding="utf-8")
        seq = (CANON / "IFC_SEQ.puml").read_text(encoding="utf-8").replace("@startuml IFC_SEQ", "@startuml IE-0270_SEQ")
        (self.uml / "IE-0270_SEQ.puml").write_text(seq.replace("@enduml", 'P1 ->> P2 : %getenv("FLPW") (IE-0270)\n@enduml'),
                                                   encoding="utf-8")
        rep_p = self.tmp / "ICD" / "X" / "icd_render_report.json"
        rc, out = run_main(IC.main, [str(self.uml), "--report", str(rep_p), "--summary", "--draft", "--project-root", str(self.tmp)])
        self.assertEqual(rc, 1, out)
        rep = json.loads(rep_p.read_text(encoding="utf-8"))
        self.assertEqual(rep["tool"], "icd_render_check")
        self.assertFalse(rep["ok"])
        self.assertEqual(rep["figure_rule"]["profile"], "sdd-v1")             # 프로젝트에 공통 프로파일이 없으면 sdd-v1
        self.assertIn("G-7", [x[0] for x in rep["figures"]["IE-0300_PKT_1.puml"]["lint"]])
        seq_r = rep["figures"]["IE-0270_SEQ.puml"]
        self.assertIs(seq_r["drawn"], False)
        self.assertIn("G-2", [x[0] for x in seq_r["lint"]])
        self.assertFalse(list((self.tmp / "ICD" / "X" / "img").glob("*.png")))   # 그리지 않았다
        self.assertTrue((self.uml / "icd_style.puml").is_file())               # 배포본 스타일을 복사했다
        self.assertTrue(out.strip().splitlines()[-1].startswith("icd_render_check — FAIL"))
        self.assertNotIn('"figures"', out)                                    # --summary: JSON 전체를 내지 않는다

    def test_common_profile_preferred(self):
        if not IC.B.jar_path().is_file():
            self.skipTest("PlantUML jar 가 없다")
        prof = self.tmp / "document_templates" / "sdd-v1-common"
        prof.mkdir(parents=True)
        (prof / "profile.json").write_text(json.dumps({"id": "sdd-v1-common", "extends": "sdd-v1",
                                                       "figure": {"body_h_mm": 215.0, "min_pt": 6.0}}), encoding="utf-8")
        (self.uml / "IE-0300_PKT.puml").write_text("@startuml IE-0300_PKT\n@enduml\n", encoding="utf-8")
        rep_p = self.tmp / "rep.json"
        run_main(IC.main, [str(self.uml), "--report", str(rep_p), "--draft", "--project-root", str(self.tmp)])
        rule = json.loads(rep_p.read_text(encoding="utf-8"))["figure_rule"]
        self.assertEqual((rule["profile"], rule["body_h_mm"], rule["min_pt"]), ("sdd-v1-common", 215.0, 6.0))

    def test_changed_style_is_violation(self):
        if not IC.B.jar_path().is_file():
            self.skipTest("PlantUML jar 가 없다")
        (self.uml / "icd_style.puml").write_text("skinparam dpi 100\n", encoding="utf-8")
        (self.uml / "IE-0300_PKT.puml").write_text("@startuml IE-0300_PKT\n@enduml\n", encoding="utf-8")
        rep_p = self.tmp / "rep.json"
        rc, _ = run_main(IC.main, [str(self.uml), "--report", str(rep_p), "--draft", "--project-root", str(self.tmp)])
        self.assertEqual(rc, 1)
        self.assertIn("G-1", [p[0] for p in json.loads(rep_p.read_text(encoding="utf-8"))["problems"]])

    def test_split_continuation_does_not_leak(self):
        """검토 실증 그림(줄 끝 '\\' 로 %getenv 를 나눔) — 그리지 않고, 비밀 값이 보고·표준출력·그림 폴더에 없다."""
        if not IC.B.jar_path().is_file():
            self.skipTest("PlantUML jar 가 없다")
        os.environ["ICDREVIEW_SECRET"] = "LEAKED1234"
        self.addCleanup(os.environ.pop, "ICDREVIEW_SECRET", None)
        (self.uml / "IE-0270_SEQ.puml").write_text(
            '@startuml IE-0270_SEQ\n!include icd_style.puml\nautonumber\nparticipant "A\\n(X)" as P1\n'
            'note over P1: SECRET IS %getenv\\\n("ICDREVIEW_SECRET")\n@enduml\n', encoding="utf-8")
        rep_p = self.tmp / "rep.json"
        rc, out = run_main(IC.main, [str(self.uml), "--report", str(rep_p), "--summary", "--draft", "--project-root", str(self.tmp)])
        self.assertEqual(rc, 1, out)
        r = json.loads(rep_p.read_text(encoding="utf-8"))["figures"]["IE-0270_SEQ.puml"]
        self.assertIs(r["drawn"], False)
        self.assertIn("G-1", [x[0] for x in r["lint"]])
        self.assertNotIn("LEAKED1234", rep_p.read_text(encoding="utf-8") + out)
        self.assertFalse(list((self.tmp / "ICD" / "X" / "img").glob("*")))

    def test_links_are_not_read_or_written_through(self):
        if not IC.B.jar_path().is_file():
            self.skipTest("PlantUML jar 가 없다")
        outside = self.tmp / "outside.puml"
        outside.write_text("@startuml IE-0270_SEQ\n!include icd_style.puml\nskinparam handwritten true\n' SECRET-LINE #abc123\n@enduml\n",
                           encoding="utf-8")
        made = {}
        for name, mk in (("IE-0270_SEQ.puml", os.symlink), ("IE-0280_SEQ.puml", os.link)):
            try:
                mk(outside, self.uml / name)
                made[name] = mk.__name__
            except (OSError, NotImplementedError, AttributeError):
                pass
        if not made:
            self.skipTest("링크를 만들 수 없다")
        img = self.tmp / "ICD" / "X" / "img"
        img.mkdir()
        victim = self.tmp / "victim.png"
        victim.write_bytes(b"KEEP")
        try:
            os.symlink(victim, img / "IE-0270_SEQ.png")
        except (OSError, NotImplementedError):
            pass
        rep_p = self.tmp / "rep.json"
        rc, out = run_main(IC.main, [str(self.uml), "--report", str(rep_p), "--summary", "--draft", "--project-root", str(self.tmp)])
        rep_txt = rep_p.read_text(encoding="utf-8")
        rep = json.loads(rep_txt)
        for name in made:
            with self.subTest(link=made[name]):
                r = rep["figures"][name]
                self.assertIs(r["drawn"], False)
                self.assertIn("링크", r["lint"][0][1])
        self.assertNotIn("SECRET-LINE", rep_txt + out)                   # 링크된 남의 글을 읽지 않았다
        self.assertEqual(victim.read_bytes(), b"KEEP")                   # 그림 자리 링크를 따라 쓰지 않았다
        self.assertEqual(rc, 1)

    def test_out_folder_link_is_refused(self):
        target = self.tmp / "elsewhere"
        target.mkdir()
        try:
            os.symlink(target, self.tmp / "ICD" / "X" / "img", target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("링크를 만들 수 없다")
        (self.uml / "IE-0300_PKT.puml").write_text("@startuml IE-0300_PKT\n@enduml\n", encoding="utf-8")
        rc, out = run_main(IC.main, [str(self.uml), "--summary", "--draft", "--project-root", str(self.tmp)])
        self.assertEqual(rc, 2, out)
        self.assertEqual(list(target.iterdir()), [])

    def test_tampered_canon_style_stops(self):
        (self.uml / "IE-0300_PKT.puml").write_text("@startuml IE-0300_PKT\n@enduml\n", encoding="utf-8")
        with mock.patch.dict(IC.STYLE_SHA, {"icd_style.puml": "0" * 64}):
            rc, out = run_main(IC.main, [str(self.uml), "--summary", "--draft", "--project-root", str(self.tmp)])
        self.assertEqual(rc, 3, out)
        self.assertFalse((self.uml / "icd_style.puml").exists())          # 멈추기 전에 아무것도 쓰지 않았다

    def test_not_a_figure_is_not_echoed(self):
        if not IC.B.jar_path().is_file():
            self.skipTest("PlantUML jar 가 없다")
        (self.uml / "IE-0270_SEQ.puml").write_text("password=#abc123\nhost 10.1.2.3\nskinparam x\n", encoding="utf-8")
        rep_p = self.tmp / "rep.json"
        rc, out = run_main(IC.main, [str(self.uml), "--report", str(rep_p), "--summary", "--draft", "--project-root", str(self.tmp)])
        txt = rep_p.read_text(encoding="utf-8") + out
        self.assertEqual(rc, 1)
        for leak in ("abc123", "10.1.2.3", "skinparam x"):
            self.assertNotIn(leak, txt)                                   # 꼴이 아닌 파일은 위반 글로 되풀이하지 않는다

    def test_missing_folder(self):
        rc, out = run_main(IC.main, [str(self.tmp / "none"), "--summary"])
        self.assertEqual(rc, 2, out)


@unittest.skipUnless(HAS_SDD and shutil.which("java"), "java 또는 sdd-uml 이 없다")
class TestRenderTemplates(unittest.TestCase):
    """견본 4장을 초안으로 그린다(이 PC 글꼴 — 크기는 제출용과 다를 수 있다). 그려지고 PNG·SVG 가 생기는지만 본다."""
    def test_draft_render(self):
        if not IC.B.jar_path().is_file():
            self.skipTest("PlantUML jar 가 없다")
        tmp = Path(tempfile.mkdtemp(prefix="icd_r_"))
        self.addCleanup(shutil.rmtree, tmp, True)
        uml = tmp / "template" / "uml"
        shutil.copytree(CANON, uml)
        rep_p = tmp / "template" / "icd_render_report.json"
        rc, out = run_main(IC.main, [str(uml), "--report", str(rep_p), "--summary", "--templates", "--draft",
                                     "--project-root", str(tmp)])
        rep = json.loads(rep_p.read_text(encoding="utf-8"))
        self.assertEqual(sorted(rep["figures"]), ["IFC_CTX.puml", "IFC_NET.puml", "IFC_SEQ.puml", "IFC_STATE.puml"], out)
        for name, r in rep["figures"].items():
            with self.subTest(name=name):
                self.assertFalse([x for x in r["lint"] if x[0] in ("G-1", "G-2", "G-3", "G-7", "ERR")], r["lint"])
                self.assertTrue((tmp / "template" / "img" / (name[:-5] + ".png")).is_file())
                self.assertTrue(r.get("size_mm"))
        self.assertIn(rc, (0, 1))
        self.assertTrue(rep["templates"])


class TestSpecSizes(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="icd_s_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.img = self.tmp / "output_docs" / "ICD" / "MHS" / "img"
        self.img.mkdir(parents=True)
        for n in ("ICD-MHS_CTX_EXT.png", "IE-0270_SEQ.png", "II-0010_STATE.png"):
            (self.img / n).write_bytes(b"\x89PNG")
        self.rep = {"tool": "icd_render_check", "out": "K:\\w\\drmHWP\\output_docs\\ICD\\MHS\\img", "problems": [],
                    "summary": {"draft": False}, "figures": {
                        "ICD-MHS_CTX_EXT.puml": {"lint": [], "size_mm": [140.3, 85.6]},
                        "IE-0270_SEQ.puml": {"lint": [], "size_mm": [150.0, 147.94]},
                        "II-0010_STATE.puml": {"lint": [["F-17", "오류 상태가 없다"]], "size_mm": [60.0, 70.0]}}}
        self.rp = self.tmp / "rep.json"
        self.rp.write_text(json.dumps(self.rep, ensure_ascii=False), encoding="utf-8")
        self.spec = self.tmp / "output_docs" / "ICD" / "MHS" / "ICD_MHS_spec.md"
        body = ("# 제목\r\n"
                '![구성도](output_docs/ICD/MHS/img/ICD-MHS_CTX_EXT.png "140.3x85.6")\r\n'
                '![절차](output_docs/ICD/MHS/img/IE-0270_SEQ.png "128.4x121.3")\r\n'
                "```\r\n![코드 안](output_docs/ICD/MHS/img/IE-0270_SEQ.png \"1x1\")\r\n```\r\n"
                "~~~\r\n![물결 울타리 안](output_docs/ICD/MHS/img/IE-0270_SEQ.png \"2x2\")\r\n~~~\r\n"
                "본문\u2028이어진 글\r\n"
                "![사진](reference/photo.png \"50x40\")\r\n")
        self.spec.write_bytes(b"\xef\xbb\xbf" + body.encode("utf-8"))

    def run_sizes(self, *extra):
        old = os.getcwd()
        os.chdir(self.tmp)
        try:
            return run_main(SS.main, [str(self.spec), str(self.rp), *extra])
        finally:
            os.chdir(old)

    def test_report_only(self):
        before = self.spec.read_bytes()
        rc, out = self.run_sizes()
        self.assertEqual(rc, 1, out)
        self.assertIn("128.4x121.3 → 보고 150x147.9", out)
        self.assertNotIn("II-0010_STATE 를 명세에 넣지 않았다", out)       # 위반 그림은 '넣지 않음' 목록에서 뺀다(위반으로 따로 알린다)
        self.assertIn("ICD 그림 이름이 아니다", out)                       # photo.png — 크기를 보지 않는다
        self.assertEqual(self.spec.read_bytes(), before)                  # --write 없이는 고치지 않는다

    def test_write_keeps_bom_crlf_and_code_block(self):
        n_before = self.spec.read_bytes().count(b"\r\n")
        rc, out = self.run_sizes("--write")
        self.assertEqual(rc, 0, out)
        raw = self.spec.read_bytes()
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
        text = raw[3:].decode("utf-8")
        self.assertIn('![절차](output_docs/ICD/MHS/img/IE-0270_SEQ.png "150x147.9")\r\n', text)
        self.assertIn('IE-0270_SEQ.png "1x1")\r\n', text)                  # 코드 블록 안은 그대로
        self.assertIn('IE-0270_SEQ.png "2x2")\r\n', text)                  # ~~~ 울타리 안도 그대로
        self.assertIn("본문\u2028이어진 글\r\n", text)                       # \n 으로만 나눈다
        self.assertEqual(raw.count(b"\r\n"), n_before)                   # 줄 수·줄 끝 그대로
        self.assertNotIn(b"\n", raw.replace(b"\r\n", b""))
        rc, out = self.run_sizes()
        self.assertEqual(rc, 0, out)

    def test_issues(self):
        rep = dict(self.rep, out="K:\\w\\drmHWP\\output_docs\\ICD\\OTHER\\img", summary={"draft": True})
        self.rp.write_text(json.dumps(rep, ensure_ascii=False), encoding="utf-8")
        with open(self.spec, "ab") as f:
            f.write('![상태](output_docs/ICD/MHS/img/II-0010_STATE.png "60x70")\r\n'
                    '![없는 그림](output_docs/ICD/MHS/img/IE-0400_SEQ.png "10x10")\r\n'.encode("utf-8"))
        rc, out = self.run_sizes("--write")
        self.assertEqual(rc, 1, out)
        for want in ("초안", "보고의 그림 폴더(…/ICD/OTHER/img)와 다르다", "위반이 있는 그림이다(F-17)", "보고에 없는 ICD 그림이다"):
            self.assertIn(want, out)

    def test_not_a_report(self):
        self.rp.write_text("{}", encoding="utf-8")
        rc, out = self.run_sizes()
        self.assertEqual(rc, 2, out)


@unittest.skipUnless(shutil.which("gcc") and shutil.which("readelf"), "gcc·readelf 가 없다")
class TestStruct2icd(unittest.TestCase):
    def test_offsets_from_dwarf(self):
        tmp = Path(tempfile.mkdtemp(prefix="icd_c_"))
        self.addCleanup(shutil.rmtree, tmp, True)
        h = tmp / "msg.h"
        h.write_text("#include <stdint.h>\ntypedef struct {\n  uint8_t kind;   /* 종류 */\n  uint32_t count; /* 개수 */\n"
                     "  uint16_t crc;\n} MSG_T;\n", encoding="utf-8")
        out = tmp / "msg.json"
        p = subprocess.run([sys.executable, str(RUNTIME / "struct2icd.py"), str(h), "MSG_T", "--root", str(tmp),
                            "--json", str(out), "--md", str(tmp / "msg.md"), "--expect-abi", "any"],
                           capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(p.returncode, 0, p.stderr)
        d = json.loads(out.read_text(encoding="utf-8"))
        text = json.dumps(d, ensure_ascii=False)
        for name in ("kind", "count", "crc"):
            self.assertIn(name, text)
        self.assertIn("종류", (tmp / "msg.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
