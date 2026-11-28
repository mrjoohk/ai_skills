"""앞부분 고치기(front_edit — 표지 그림·제·개정 이력서 줄, drmHWP P-175·P-177) — 가짜 COM 으로 작성기·합치기 길을 시험한다.

가짜 한/글의 표 칸 들어가기(ShapeObjTableSelCell → Cancel)·칸 지우기(MoveListBegin → MoveSelListEnd → Delete)는 실측 전 가정이다
(칸 들어가기는 P-132 probe9 실측과 같은 길). 쓴 뒤 HWPML 대조가 가정이 틀린 경우를 잡는지(저장 안 함) 음성 대조로 본다.
"""
import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_write as tw           # noqa: E402  (경로·가짜 한/글·합성 템플릿)
import write_doc as wd            # noqa: E402
import merge_doc as md            # noqa: E402
import front_edit as fe           # noqa: E402
import hwpx_api as api            # noqa: E402
from fake_hwp import FakeHwp, make_env   # noqa: E402

ST = {n: i for i, n in enumerate(tw.STYLES)}


def SP(text, style, para="0", char="0"):
    return '<P ParaShape="%s" Style="%d"><TEXT CharShape="%s"><CHAR>%s</CHAR></TEXT></P>' % (para, style, char, text)


DIRECT = ("90", "91")             # 직접 서식(첫 데이터 줄만 — 실측: Ver 1.0 일자는 밑줄 없음·버전은 가운데)


def table(rows, styles, direct=None):
    """rows[r][c] 글자, styles[r][c] 스타일 이름(빈 글자 칸도 그 스타일 빈 문단)."""
    body = "".join("<ROW>%s</ROW>" % "".join(
        '<CELL ColAddr="%d" RowAddr="%d" RowSpan="1" ColSpan="1"><PARALIST>%s</PARALIST></CELL>'
        % (c, r, SP(x, ST[styles[r][c]], *(DIRECT if direct == (r, c) or direct == r else ("0", "0")))) for c, x in enumerate(row)) for r, row in enumerate(rows))
    return '<P ParaShape="0" Style="0"><TEXT CharShape="0"><TABLE ColCount="%d" RowCount="%d">%s</TABLE></TEXT></P>' % (
        len(rows[0]), len(rows), body)


HIST = [["제·개정 일자", "버전번호", "개정내용", "관련근거"],
        ["{{발행일자}}", " V0.1", "신규 제정", ""],
        ["{{발행일자}}", " V0.2", "ooo 기능 추가", "ROC 수정"],
        ["", "", "", ""], ["", "", "", ""]]
HIST_ST = [["05_도표내용_항목제목"] * 4] + [["09_표지_장비명", "03_본문_내용", "06_도표내용_본문중앙", "06_도표내용_본문중앙"]] * 2 \
    + [["바탕글"] * 4] * 2


def template_front_hwpml(cover_text=""):
    """공통 템플릿 앞부분 흉내: 표지 그림 칸(1×1 빈 표) · 발행일자 · 이력서 제목 + 4열 표(데이터 줄 4 — 둘은 양식 예시)."""
    cover = table([[cover_text]], [["바탕글"]])
    hist = SP("제·개정 이력서", ST["08_표지_제목"]) + table(HIST, HIST_ST, direct=1)
    toc = tw.P("목     차", 1)
    base = tw.template_hwpml().replace("</PARASHAPELIST>", '<PARASHAPE Id="90" Align="Center" HeadingType="None"/></PARASHAPELIST>'
                                       '<CHARSHAPELIST><CHARSHAPE Id="0" Height="1200"><UNDERLINE Type="Bottom"/></CHARSHAPE>'
                                       '<CHARSHAPE Id="91" Height="1000"/></CHARSHAPELIST>', 1)
    return base.replace(toc, cover + tw.P("{{발행일자}}") + hist + toc, 1)


ROWS = [["2023.12.15.", "Ver 1.0", "신규 제정", ""], ["2024.10.11.", "Ver 1.1", "식별자 규칙 수정", ""],
        ["2026.11.20.", "Ver 1.2", "CSU 설계 갱신, 식별자 정리", ""]]
FRONT = {"cover_picture": {"file": "img/cover.png", "size": [85.1, 70.6]},
         "revision": {"title": "제·개정 이력서", "rows": ROWS}}


def spec(extra=FRONT):
    head = {"template": "tpl/common.hwpx", "out": "out/doc.hwpx",
            "keys": {"{{문서명}}": "설계기술서", "{{문서영문명}}": "SDD", "{{과제명}}": "시험 과제",
                     "{{발행일자}}": ["2026.11.20.", "2023.12.15.", "2026.11.20."]},
            "front": {"V0.1": "Ver 1.0", "V0.2": "Ver 1.2"}}
    head.update(extra)
    return "# 명세\n```json\n%s\n```\n# 개요\n본문 글.\n" % json.dumps(head, ensure_ascii=False)


class Base(tw.Base):
    def setUp(self):
        super().setUp()
        (self.tmp / "img").mkdir()
        (self.tmp / "img" / "cover.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 16)

    def fake(self, cls=FakeHwp, cover_text="", **kw):
        f = cls(docs={"common.hwpx": template_front_hwpml(cover_text)}, **kw)
        f.cell_style_resets_char = True
        return f

    def doc(self):
        return fe.read(self.f.docs["doc.hwpx"])


class CheckSpec(unittest.TestCase):
    def test_ok_and_defaults(self):
        got = fe.check({"revision": {"rows": [["a", "b"]]}, "cover_picture": {"file": "x/c.wmf", "size": [10, 20]}})
        self.assertEqual(got["revision"]["title"], fe.REV_TITLE)
        self.assertEqual(got["cover_picture"]["size"], [10.0, 20.0])
        self.assertEqual(fe.check({}), {})

    def test_bad(self):
        bad = [{"cover_picture": {"file": "c.txt", "size": [10, 10]}}, {"cover_picture": {"file": "../c.png", "size": [10, 10]}},
               {"cover_picture": {"file": "C:/c.png", "size": [10, 10]}}, {"cover_picture": {"file": "c.png", "size": [1, 10]}},
               {"cover_picture": {"file": "c.png", "size": [10]}}, {"cover_picture": {"file": "c.png", "size": [True, 10]}},
               {"cover_picture": {"file": "c.png", "size": [10, 10], "x": 1}}, {"cover_picture": "c.png"},
               {"revision": {"rows": []}}, {"revision": {"rows": [["a"], ["a", "b"]]}}, {"revision": {"rows": [[1]]}},
               {"revision": {"rows": [["{{키}}"]]}}, {"revision": {"rows": [["a\tb"]]}}, {"revision": {"title": "", "rows": [["a"]]}},
               {"revision": {"rows": [["a"]], "z": 1}}, {"revision": [["a"]]}]
        for b in bad:
            with self.subTest(b=b):
                with self.assertRaises(fe.SpecError):
                    fe.check(b)

    def test_parse_spec_refuses(self):
        with self.assertRaises(wd.SpecError):
            wd.parse_spec(spec({"revision": {"rows": []}}))


class Signature(unittest.TestCase):
    def sig(self, n, fill2):
        x = ('<M><BORDERFILL Id="1"><LEFTBORDER Type="None"/></BORDERFILL><BORDERFILL Id="2"><LEFTBORDER Type="%s" Width="0.1mm"/>'
             '<FILLBRUSH><WINDOWBRUSH FaceColor="%s" HatchStyle="-1"/></FILLBRUSH></BORDERFILL>'
             '<PARASHAPE Id="9"><PARABORDER BorderFill="%d"/></PARASHAPE></M>' % (fill2 + (n,)))
        root = fe.ET.fromstring(x)
        fills = {k: json.dumps(v, sort_keys=True) for k, v in fe.ts.border_fills(root).items()}
        # 있지 않은 변은 '-' — 두 정의에 같은 변만 둔다
        return fe._sig(root.find("PARASHAPE"), fills)

    def test_border_ids_compared_by_look(self):
        same = ("None", "4294967295")                              # 선 없음 · 색 없는 배경 = 테두리 없음과 같은 모양
        self.assertEqual(self.sig(1, same), self.sig(2, same))
        for other in (("Solid", "4294967295"), ("None", "255")):     # 선이 있거나 배경색이 있으면 다르다
            self.assertNotEqual(self.sig(1, other), self.sig(2, other))


class Locate(unittest.TestCase):
    def doc(self, cover=""):
        return fe.read(template_front_hwpml(cover))

    def test_plan(self):
        d = self.doc()
        plan = fe.locate(d, fe.check(FRONT), 10 ** 6)
        self.assertEqual((plan["cover"], plan["revision"]), (0, 1))
        # 칸 스타일 = 그 열 첫 데이터 줄(관련근거 열은 첫 줄이 비어 그 열에서 글자가 있는 첫 칸)
        self.assertEqual(plan["col_style"], ["09_표지_장비명", "03_본문_내용", "06_도표내용_본문중앙", "06_도표내용_본문중앙"])
        self.assertEqual(plan["want"][(3, 1)], "Ver 1.2")
        self.assertEqual(plan["want"][(4, 2)], "")                  # 남은 줄은 비운다

    def test_refusals(self):
        with self.assertRaises(fe.SpecError):                       # 표지 칸이 비어 있지 않다
            fe.locate(self.doc("옛 그림"), fe.check(FRONT), 10 ** 6)
        five = dict(FRONT, revision={"rows": ROWS + ROWS})
        with self.assertRaises(fe.SpecError):                       # 데이터 줄보다 많다(줄을 더하지 않는다)
            fe.locate(self.doc(), fe.check(five), 10 ** 6)
        with self.assertRaises(fe.SpecError):                       # 열 수가 다르다
            fe.locate(self.doc(), fe.check({"revision": {"rows": [["a", "b"]]}}), 10 ** 6)
        with self.assertRaises(fe.SpecError):                       # 제목이 없다
            fe.locate(self.doc(), fe.check({"revision": {"title": "없는 제목", "rows": ROWS}}), 10 ** 6)
        with self.assertRaises(fe.SpecError):                       # 앞부분 밖(앞부분 끝이 표보다 앞)
            fe.locate(self.doc(), fe.check(FRONT), 0)


class WritePath(Base):
    def test_cover_and_revision(self):
        r = self.run_write(self.fake(), spec())
        self.assertTrue(r["ok"], r.get("error"))
        self.assertEqual(r["front_edit"]["mismatch"], [])
        d = self.doc()
        cover = d["tables"][0]["cells"][(0, 0)]
        self.assertEqual(fe.cell_pictures(cover), [[85.1, 70.6]])
        self.assertEqual([p["align"] for p in cover if p["pictures"]], ["Center"])
        hist = d["tables"][1]
        self.assertEqual([[fe.cell_text(hist["cells"][(r, c)]) for c in range(4)] for r in range(5)],
                         [HIST[0]] + ROWS + [["", "", "", ""]])
        self.assertEqual([hist["cells"][(2, c)][0]["style"] for c in range(3)],
                         ["09_표지_장비명", "03_본문_내용", "06_도표내용_본문중앙"])      # 새 줄(Ver 1.1)도 Ver 1.0 줄 양식
        # 새 줄·둘째 줄도 Ver 1.0 줄의 직접 서식(문단 모양·글자 모양)까지 같다 — 글자가 같은 기준 칸은 건드리지 않는다
        for c in range(3):
            for r_ in (1, 2, 3):
                self.assertEqual(hist["cells"][(r_, c)][0]["align"], "Center")
                self.assertEqual(hist["cells"][(r_, c)][0]["char"], hist["cells"][(1, c)][0]["char"])
                self.assertIn(("Height", "1000"), hist["cells"][(r_, c)][0]["char"][0][0])
        self.assertEqual(r["front_edit"]["revision"]["kept"], [(1, 2)])
        self.assertEqual(r["front_edit"]["revision"]["cells"], 15)

    def test_revision_only_multiline(self):
        rows = [["2023.12.15.", "Ver 1.0", "신규 제정", ""], ["2026.11.20.", "Ver 1.2", "가 수정\n나 추가", ""]]
        r = self.run_write(self.fake(), spec({"revision": {"rows": rows}}))
        self.assertTrue(r["ok"], r.get("error"))
        hist = self.doc()["tables"][1]
        self.assertEqual([p["text"] for p in hist["cells"][(2, 2)]], ["가 수정", "나 추가"])
        self.assertEqual(fe.cell_text(hist["cells"][(3, 1)]), "")
        self.assertEqual(fe.cell_pictures(self.doc()["tables"][0]["cells"][(0, 0)]), [])

    def test_bold_cell_in_document_without_char_shapes(self):
        """글자 모양 목록이 없는 흉내 문서 + 굵은 칸([[b]]) 본문 — 굵게가 빈 정의를 만들어도 이력서는 다르지 않다(P-195: 관문이
        '글자 모양이 기준 칸과 다르다: []' 로 막던 것)."""
        x = template_front_hwpml()
        a, b = x.index("<CHARSHAPELIST>"), x.index("</CHARSHAPELIST>") + len("</CHARSHAPELIST>")
        x = x[:a] + x[b:].replace('CharShape="91"', 'CharShape="0"')
        f = FakeHwp(docs={"common.hwpx": x})
        body = "\n## 절\n표: 등급 표\n| [[h]]가 | [[h]]나 |\n| [[b]]굵게 | 글 |\n"
        r = self.run_write(f, spec({"revision": FRONT["revision"]}) + body)
        self.assertTrue(r["ok"], r.get("error"))
        self.assertIn("<CHARSHAPELIST>", f.docs["doc.hwpx"])                  # 굵게가 정의 목록을 만들었다(재현 조건)
        self.assertEqual(r["front_edit"]["mismatch"], [])

    def test_undefined_shape_is_not_a_real_shape(self):
        self.assertNotEqual(fe._sig(fe.ET.fromstring('<CHARSHAPE Id="1" Height="1000"/>')), fe.NO_SHAPE)
        self.assertEqual(fe._sig(fe.ET.fromstring('<CHARSHAPE Id="1"/>')), fe.NO_SHAPE)

    def test_refused_before_edit(self):
        with self.assertRaises(wd.SpecError):
            self.run_write(self.fake(cover_text="옛 그림"), spec())
        self.assertNotIn(("Run", "BreakPara"), self.f.log)
        self.assertEqual(self.saves(), [])
        (self.tmp / "img" / "cover.png").unlink()
        with self.assertRaises(wd.SpecError):                       # 그림 파일이 없다
            self.run_write(self.fake(), spec())
        self.assertEqual(self.saves(), [])

    def test_negative_controls_not_saved(self):
        f = self.fake()
        f.table_enter_mode = "stay"                                 # 칸으로 들어가지 못함
        with self.assertRaises(api.EditFailed):
            self.run_write(f, spec())
        self.assertEqual(self.saves(), [])
        f = self.fake()
        f.cell_clear_mode = "ignore"                                # 칸 지우기가 듣지 않음 — 옛 글자 뒤에 붙는다
        r = self.run_write(f, spec())
        self.assertFalse(r["ok"])
        self.assertIn("앞부분", r["error"])
        self.assertEqual(self.saves(), [])
        f = self.fake()
        f.shape_mode = "ignore"                                     # 직접 서식을 옮기지 못함(r8 결함 — 스타일만 같음)
        r = self.run_write(f, spec())
        self.assertFalse(r["ok"])
        self.assertIn("모양", r["error"])
        self.assertEqual(self.saves(), [])
        f = self.fake()
        f.picture_mode = "fail"                                     # 그림 넣기 실패
        with self.assertRaises(api.EditFailed):
            self.run_write(f, spec())
        self.assertEqual(self.saves(), [])


class MergePath(Base):
    def run_merge(self, fake, front):
        self.f = fake
        fake.docs["base.hwpx"] = fake.docs["common.hwpx"]
        (self.tmp / "out").mkdir(exist_ok=True)
        tgt = self.tmp / "tpl" / "base.hwpx"
        tgt.write_bytes(self.src)
        old = md.ROOT
        md.ROOT = self.tmp
        try:
            d, p, k, _ = make_env(fake)
            with api.HwpxSession(session=self._orig(dispatch=d, pids=p, killer=k, sleep=lambda t: None)) as s:
                return md.merge(s, tgt, [], self.tmp / "out" / "new.hwpx", log=lambda m: None, front=front)
        finally:
            md.ROOT = old

    def test_front_only_merge(self):
        r = self.run_merge(self.fake(), fe.check(FRONT))
        self.assertTrue(r["ok"], r.get("error"))
        d = fe.read(self.f.docs["new.hwpx"])
        self.assertEqual([[fe.cell_text(d["tables"][1]["cells"][(r_, c)]) for c in range(4)] for r_ in range(1, 4)], ROWS)
        self.assertEqual(fe.cell_pictures(d["tables"][0]["cells"][(0, 0)]), [[85.1, 70.6]])

    def test_merge_negative(self):
        f = self.fake()
        f.cell_clear_mode = "ignore"
        r = self.run_merge(f, fe.check(FRONT))
        self.assertFalse(r["ok"])
        self.assertIn("앞부분", r["error"])

    def test_load_front(self):
        part = {"file": "output_docs/x/A.hwpx", "start": {"text": "개 요", "level": 1}, "end": None}
        self.assertEqual(md.load_front(json.dumps({"parts": [part]})), {})
        self.assertEqual(md.load_front(json.dumps(dict(FRONT, parts=[part])))["revision"]["rows"], ROWS)
        with self.assertRaises(md.SpecError):
            md.load_front(json.dumps({"parts": [part], "revision": {"rows": []}}))
        self.assertEqual(md.front_end([("text", "바탕글", "표지"), ("text", "COMSAF 개요 1", "개요")]), 1)
        with self.assertRaises(md.SpecError):
            md.front_end([("text", "바탕글", "표지")])


class FakeGate(unittest.TestCase):
    """가짜 쓰기(브리지 write 앞 관문)가 표지 그림·이력서 줄이 든 명세를 끝까지 흉내 낸다(ICD 세션 알림 — 표지 그림 파일을 임시 폴더로
    옮기지 않아 늘 막혔다)."""

    def setUp(self):
        import shutil
        import tempfile
        from unittest import mock
        import fake_write as fw
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, True)
        src = Path(wd.profiles.load_profile(root=wd.ROOT)["_path"]).parent
        shutil.copytree(src, self.root / "document_templates" / "technical-report")
        (self.root / "img").mkdir()
        (self.root / "img" / "cover.png").write_bytes(b"\x89PNG")
        self.fw = fw
        self.enterContext(mock.patch.object(fw, "ROOT", self.root))
        self.enterContext(mock.patch.object(fw, "template", lambda *a: template_front_hwpml()))
        f = fw.Extra.cell_style_resets_char
        fw.Extra.cell_style_resets_char = True
        self.addCleanup(setattr, fw.Extra, "cell_style_resets_char", f)

    def run_gate(self, extra=FRONT):
        p = self.root / "spec.md"
        p.write_text(spec(extra), encoding="utf-8")
        return self.fw.run(p)

    def test_cover_and_revision_pass(self):
        out = self.run_gate()
        for key in ("pictures=True", "pictures=False"):
            self.assertTrue(out[key]["ok"], out[key]["error"])
            self.assertEqual(out[key]["warnings"], [])
        self.assertTrue((self.root / "img" / "cover.png").is_file())     # 저장소 파일은 그대로

    def test_model_placeholder_in_cover_cell(self):
        """프로젝트 모델처럼 표지 칸에 크기 없는 자리 표시 그림이 있으면 칸 밖으로 옮겨 통과, 실제 그림(크기 있음)이면 거절."""
        def tpl(pic):
            i = template_front_hwpml().index("<TABLE")
            x = template_front_hwpml()
            return x[:i] + x[i:].replace("<CHAR></CHAR>", pic, 1)
        x = tpl(self.fw.PLACEHOLDER_PIC)
        self.assertEqual(fe.cell_pictures(fe.read(x)["tables"][0]["cells"][(0, 0)]), [None])
        y = self.fw.free_cover(x)
        self.assertEqual(fe.cell_pictures(fe.read(y)["tables"][0]["cells"][(0, 0)]), [])
        self.assertEqual(y.count("<PICTURE"), x.count("<PICTURE"))       # 개체 수(번호 셈)는 그대로
        self.assertEqual(self.fw.free_cover(template_front_hwpml()), template_front_hwpml())
        self.fw.template = lambda *a: x
        out = self.run_gate()
        self.assertTrue(out["pictures=True"]["ok"], out["pictures=True"]["error"])
        self.fw.template = lambda *a: tpl('<PICTURE><SHAPEOBJECT NumberingType="Figure"><SIZE Width="100" Height="100"/></SHAPEOBJECT></PICTURE>')
        with self.assertRaises(wd.SpecError):
            self.run_gate()

    def test_missing_cover_is_spec_error(self):
        (self.root / "img" / "cover.png").unlink()
        with self.assertRaises(wd.SpecError) as e:
            self.run_gate()
        self.assertIn("표지 그림 파일이 없다", str(e.exception))

    def test_outside_cover_refused(self):
        bad = dict(FRONT, cover_picture={"file": "../x.png", "size": [10, 10]})
        with self.assertRaises((wd.SpecError, self.fw.PathRefused)):
            self.run_gate(bad)


if __name__ == "__main__":
    unittest.main()
