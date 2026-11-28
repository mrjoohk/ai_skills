"""앞부분 도구(runtime/front_doc.py, drmHWP P-132 — 브리지 front 연산) 시험 — 가짜 COM·합성 문서. 가짜의 차례 만들기는 실측(front_poc·probe, 11-16)의 결과 꼴을
흉내 낸다: Type 1 만, 머리 줄·빈 문단, 캡션 없는 개체의 빈 항목, 쪽 = 그 문단의 인쇄 쪽. 표지 옮기기는 끼워 넣기 흉내(InsertFile)."""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parents[1] / "backends" / "hwp" / "tests"))
import front_doc as fd            # noqa: E402
import hwp_session as hs          # noqa: E402
import hwpx_api as api            # noqa: E402
from fake_hwp import FakeHwp, make_env, DECL16   # noqa: E402

STYLES = ["바탕글", "08_표지_제목", "11_표지_목차", "03_본문_내용", "04_도표그림_제목"] + ["COMSAF 개요 %d" % i for i in range(1, 8)]
BASE, TITLE, ENTRY, BODY, FIG = 0, 1, 2, 3, 4
DRM = b"BMS DocuRay\x03\x01" + b"\x00" * 32


def H(n):
    return STYLES.index("COMSAF 개요 %d" % n)


def P(text="", style=BASE, extra=""):
    ps = int(STYLES[style][-1]) if STYLES[style].startswith("COMSAF") else 0
    return '<P ParaShape="%d" Style="%d"><TEXT CharShape="0">%s<CHAR>%s</CHAR></TEXT></P>' % (ps, style, extra, text)


def CAP(kind, n, title):
    return ('<CAPTION Side="Bottom"><PARALIST><P ParaShape="0" Style="%d"><TEXT CharShape="0"><CHAR>%s </CHAR>'
            '<AUTONUM Number="%d" NumberType="%s"/><CHAR> %s</CHAR></TEXT></P></PARALIST></CAPTION>'
            % (FIG, kind, n, "Table" if kind == "표" else "Figure", title))


def PIC(cap=None, w=14600, h=8760):
    return ('<PICTURE><SHAPEOBJECT NumberingType="Figure"><SIZE Width="%d" Height="%d"/>%s</SHAPEOBJECT></PICTURE>'
            % (w, h, cap or ""))


def TBL(inner="", cap=None, w=26960, h=22080):
    return ('<TABLE ColCount="1" RowCount="1"><SHAPEOBJECT><SIZE Width="%d" Height="%d"/>%s</SHAPEOBJECT><ROW><CELL ColAddr="0" '
            'RowAddr="0"><PARALIST><P ParaShape="0" Style="0"><TEXT CharShape="0">%s</TEXT></P></PARALIST></CELL></ROW></TABLE>'
            % (w, h, cap or "", inner))


def OBJ(obj, style=BASE, newnum=None):
    nn = '<NEWNUM Number="1" NumberType="%s"/>' % newnum if newnum else ""
    return '<P ParaShape="0" Style="%d"><TEXT CharShape="0">%s%s</TEXT></P>' % (style, nn, obj)


def doc(front, body):
    st = "".join('<STYLE Id="%d" Name="%s" ParaShape="%d"/>' % (i, n, int(n[-1]) if n.startswith("COMSAF") else 0)
                 for i, n in enumerate(STYLES))
    ps = '<PARASHAPE Id="0" HeadingType="None" Level="0"/>' + "".join(
        '<PARASHAPE Id="%d" HeadingType="Outline" Level="%d"/>' % (k + 1, k) for k in range(7))
    return (DECL16 + '<HWPML Version="2.91"><HEAD SecCnt="2"><MAPPINGTABLE><STYLELIST>%s</STYLELIST>'
            '<PARASHAPELIST>%s</PARASHAPELIST></MAPPINGTABLE></HEAD><BODY><SECTION Id="0">%s</SECTION>'
            '<SECTION Id="1">%s</SECTION></BODY></HWPML>' % (st, ps, "".join(front), "".join(body)))


def front_part(cover_inner="", toc=None):
    """공통 템플릿 앞부분 꼴: 문서번호 · 표지 1×1 표 · 발행일자 · 경고 표(캡션 없음) · 목차 세 자리(제목 + 빈 문단)."""
    toc = toc or {}
    out = [P("문서번호 : X"), P("(Ver 1.0)"), OBJ(TBL(cover_inner)), P("2026.10."), OBJ(TBL("<CHAR>경 고</CHAR>")),
           P("목     차", TITLE), P("", TITLE)] + [P(t, ENTRY) for t in toc.get("목차", [])] + [P(), P(),
           P("표  목  차", TITLE), P()] + [P(t, ENTRY) for t in toc.get("표목차", [])] + [P(),
           P("그 림 목 차", TITLE), P()] + [P(t, ENTRY) for t in toc.get("그림목차", [])] + [P()]
    return out


def body_part(newnum=True):
    """작성기 꼴 본문 — 첫 캡션 표·그림 문단에 '새 번호로 시작'(P-050, newnum=False 면 없음)."""
    return [P("개 요", H(1), '<NEWNUM Number="1" NumberType="Page"/>'), P("적용범위", H(2)), P("내용", BODY),
            OBJ(TBL("<CHAR>칸</CHAR>", CAP("표", 1, "적용범위식별")), newnum=newnum and "Table"), P("체계", H(2)),
            OBJ(PIC(CAP("그림", 1, "체계 개념")), newnum=newnum and "Figure"), OBJ(TBL("<CHAR>캡션 없는 표</CHAR>")),
            P("세부", H(3)), OBJ(PIC(CAP("그림", 2, "운용 화면"))), P("참고", H(1))]


TARGET = doc(front_part(), body_part())
COVER_SRC = doc(front_part(PIC(w=24122, h=20013)), body_part())


class TestPure(unittest.TestCase):
    def test_read_doc(self):
        d = fd.read_doc(TARGET)
        self.assertEqual([lv for lv, _, _ in d["heads"]], [1, 2, 2, 3, 1])
        self.assertEqual([(k, t) for k, t, _ in d["captions"]],
                         [("표", "표 1 적용범위식별"), ("그림", "그림 1 체계 개념"), ("그림", "그림 2 운용 화면")])
        regs = fd.toc_regions(d["front"])
        self.assertEqual(list(regs), ["목차", "표목차", "그림목차"])
        self.assertEqual(fd.cover_table(TARGET)[1]["cells"], 1)

    def test_para_text_tab(self):
        import xml.etree.ElementTree as ET
        p = ET.fromstring('<P><TEXT><CHAR>1.1. 적용<TAB/>3</CHAR></TEXT></P>')
        self.assertEqual(fd.para_text(p), "1.1. 적용\t3")

    def test_junk_and_headings(self):
        self.assertTrue(fd.is_junk("그림 3 "))
        self.assertTrue(fd.is_junk("표 12"))
        self.assertFalse(fd.is_junk("그림 3 개념"))
        heads = [(1, "개 요", 0), (2, "적용범위", 1)]
        self.assertEqual(fd.check_heading_entries(heads, [(0, "1. 개 요", "1"), (1, "1.1. 적용범위", "1")]), [])
        self.assertTrue(fd.check_heading_entries(heads, [(0, "1. 개 요", "1"), (1, "1.1.1. 적용범위", "1")]))   # 수준
        self.assertTrue(fd.check_heading_entries(heads, [(0, "1. 개 요", "1")]))                                 # 수
        self.assertTrue(fd.check_heading_entries(heads, [(0, "1. 개요 다름", "1"), (1, "1.1. 적용범위", "1")]))

    def test_regions_rejects(self):
        bad = doc([P("목     차", TITLE), P("그 림 목 차", TITLE), P("표  목  차", TITLE)], body_part())
        with self.assertRaises(fd.SpecError):
            fd.toc_regions(fd.read_doc(bad)["front"])
        with self.assertRaises(fd.SpecError):
            fd.toc_regions(fd.read_doc(doc([P("목     차", TITLE)], body_part()))["front"])


def _init_with(sess):
    orig = api.HwpxSession.__init__

    def init(self, *a, **kw):
        orig(self, session=sess)
    return init


class TestFront(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        for n in ("대상.hwpx", "표지.hwpx"):
            (self.tmp / n).write_bytes(DRM)
        self.out = self.tmp / "out" / "결과.hwpx"

    def run_front(self, target=TARGET, cover=True, toc=True, fake_kw=None, patch=None, docs=None):
        fake = FakeHwp(docs=dict({"대상.hwpx": target, "표지.hwpx": COVER_SRC}, **(docs or {})), **(fake_kw or {}))
        d, p, k, _ = make_env(fake)
        sess = hs.HwpSession(dispatch=d, pids=p, killer=k, sleep=lambda t: None)
        ctx = [mock.patch.object(api.HwpxSession, "__init__", _init_with(sess))] + [
            mock.patch.object(fd, n, f) for n, f in (patch or {}).items()]
        for c in ctx:
            c.start()
        try:
            with api.HwpxSession() as s:
                rec = fd.front(s, self.tmp / "대상.hwpx", self.out, cover=(self.tmp / "표지.hwpx") if cover else None,
                               toc=toc, pack=self.tmp / "out" / "pack.hwpx", log=lambda m: None)
        finally:
            for c in ctx:
                c.stop()
        return rec, fake

    def entries_of(self, x):
        dd = fd.read_doc(x)
        return {k: [t for _, t, _ in fd.entries(dd["front"], r)] for k, r in fd.toc_regions(dd["front"]).items()}

    def test_ok(self):
        rec, fake = self.run_front()
        self.assertTrue(rec["ok"], rec.get("error"))
        x = fake.docs["결과.hwpx"]
        e = self.entries_of(x)
        self.assertEqual([t.split(" ", 1)[0] for t in e["목차"]], ["1.", "1.1.", "1.2.", "1.2.1.", "2."])
        self.assertEqual(e["표목차"], ["표 1 적용범위식별"])                       # 앞부분 표 2·캡션 없는 표 = 빈 항목, 지움
        self.assertEqual(e["그림목차"], ["그림 1 체계 개념", "그림 2 운용 화면"])    # 표지 그림 = 빈 항목, 지움
        self.assertNotIn("차례&gt;", x)
        self.assertNotIn("<제목 차례>", x)
        d = fd.read_doc(x)
        regs = fd.toc_regions(d["front"])
        styles = {d["front"][i]["style"] for r in regs.values() for i, _, _ in fd.entries(d["front"], r)}
        self.assertEqual(styles, {"11_표지_목차"})
        self.assertEqual(fd.cover_table(x)[1]["pictures_mm"], [[85.1, 70.6]])
        self.assertEqual(rec["cover"]["before"]["root"], rec["cover"]["after"]["root"])
        self.assertEqual(len(d["front"]), len(fd.read_doc(TARGET)["front"]) + 5 + 1 + 2)   # 항목만 늘었다
        self.assertEqual([c[1:] for c in fake.log if c[0] == "MakeContents"], [(4, 1), (2, 1), (17, 1)])
        self.assertEqual(rec["save"]["protected"], True)
        self.assertEqual(rec["pack"]["save"]["protected"], True)
        self.assertEqual([a for _, a in fd.cover_cell_align(x)], ["Center"])     # 표지 그림 가운데 (P-132)
        self.assertIn("center", rec)

    def test_center_only_cover_picture(self):
        """표지 그림이 이미 있는 문서(목차만 새로 고침)도 그림 칸을 가운데로 — 앞부분 다른 표 칸·표지 표 크기 그대로."""
        rec, fake = self.run_front(target=COVER_SRC, cover=False)
        self.assertTrue(rec["ok"], rec.get("error"))
        x = fake.docs["결과.hwpx"]
        self.assertEqual([a for _, a in fd.cover_cell_align(x)], ["Center"])
        self.assertEqual(fd.cover_table(x)[1], fd.cover_table(COVER_SRC)[1])
        self.assertIn(("FindCtrl",), fake.log)
        picks = [c[2] for c in fake.log if c[0] == "SetPosBySet"]                        # 표지 표 문단, 그다음 본문 캡션 표(쪽 읽기 P-181)
        caps = [r for k, _, r in fd.read_doc(x)["captions"] if k == "표"]
        self.assertEqual(picks, [2] + caps)
        self.assertEqual(len([c for c in fake.log if c == ("Run", "ParagraphShapeAlignCenter")]), 1)
        self.out = self.tmp / "out" / "결과2.hwpx"                                   # 이미 가운데면 다시 하지 않는다
        rec2, fake2 = self.run_front(target=x, cover=False)
        self.assertTrue(rec2["ok"], rec2.get("error"))
        self.assertNotIn("center", rec2)

    def test_no_picture_no_center(self):
        rec, fake = self.run_front(cover=False)
        self.assertTrue(rec["ok"], rec.get("error"))
        self.assertNotIn("center", rec)
        self.assertNotIn(("Run", "ParagraphShapeAlignCenter"), fake.log)
        self.assertEqual([c[2] for c in fake.log if c[0] == "SetPosBySet"],                # 쪽을 읽는 본문 캡션 표만(P-181)
                         [r for k, _, r in fd.read_doc(fake.docs["결과.hwpx"])["captions"] if k == "표"])

    def test_center_skipped_not_saved(self):
        rec, _ = self.run_front(target=COVER_SRC, cover=False, patch={"center_cover": lambda s, rt: {}})
        self.assertFalse(rec["ok"])
        self.assertIn("가운데 정렬이 아니다", rec["error"])

    def test_center_wrong_cell_not_saved(self):
        """가운데를 다른 앞부분 표 칸에 입히면(경고 표) 칸 대조로 저장하지 않는다."""
        def wrong(s, rt):
            el = s.hwp._para_el(4)                                   # 경고 표 문단
            s.hwp.cell = {"para": 4, "k": 0, "r": 0, "c": 0, "p": 0}
            s.hwp._cell_align("Center")
            s.hwp.cell = None
            return {}
        rec, _ = self.run_front(target=COVER_SRC, cover=False, patch={"center_cover": wrong})
        self.assertFalse(rec["ok"])
        self.assertIn("칸 문단이 바뀌었다", rec["error"])

    def test_refresh(self):
        """다시 돌리면 지난 항목을 지우고 새로 만든다 — 결과가 같다(표지는 다시 넣어도 그림 하나)."""
        rec, fake = self.run_front()
        self.assertTrue(rec["ok"], rec.get("error"))
        first = fake.docs["결과.hwpx"]
        self.out = self.tmp / "out" / "결과2.hwpx"
        (self.tmp / "대상.hwpx").write_bytes(DRM)
        rec2, fake2 = self.run_front(target=first)
        self.assertTrue(rec2["ok"], rec2.get("error"))
        self.assertEqual(rec2["steps"]["목차"]["deleted"], 5)
        self.assertEqual(self.entries_of(fake2.docs["결과2.hwpx"]), self.entries_of(first))
        self.assertEqual(fd.cover_table(fake2.docs["결과2.hwpx"])[1]["pictures_mm"], [[85.1, 70.6]])

    def test_old_user_toc(self):
        """사용자가 손으로 만든 목차(빈 항목 포함)가 있는 문서 — 지우고 새로 만든다."""
        target = doc(front_part(toc={"목차": ["1. 옛 제목\t1"], "그림목차": ["그림 1 \t1", "그림 1 옛\t2"]}), body_part())
        rec, fake = self.run_front(target=target, cover=False)
        self.assertTrue(rec["ok"], rec.get("error"))
        self.assertEqual(rec["steps"]["그림목차"]["deleted"], 2)
        self.assertEqual(self.entries_of(fake.docs["결과.hwpx"])["그림목차"], ["그림 1 체계 개념", "그림 2 운용 화면"])
        self.assertEqual(rec["checks"]["목차"]["lead"], [1, 1])                 # 제목 · 빈 줄 · 항목 그대로

    def test_layout_kept(self):
        """지난 항목이 제목 바로 뒤에 있던 문서(빈 줄 없음)는 그 배치 그대로, 빈 템플릿은 제목 · 빈 줄 · 항목."""
        front = [P("문서번호 : X"), OBJ(TBL()), P("목     차", TITLE), P("1. 옛	1", ENTRY), P(), P("표  목  차", TITLE),
                 P(), P("그 림 목 차", TITLE), P()]
        rec, _ = self.run_front(target=doc(front, body_part()), cover=False)
        self.assertTrue(rec["ok"], rec.get("error"))
        self.assertEqual(rec["checks"]["목차"]["lead"], [0, 0])
        self.assertEqual(rec["checks"]["그림목차"]["lead"], [1, 1])
        self.out = self.tmp / "out" / "결과2.hwpx"
        rec, _ = self.run_front(cover=False)
        self.assertEqual(rec["checks"]["목차"]["lead"], [1, 1])

    def test_layout_moved_not_saved(self):
        """만들 때만 캐럿 자리가 틀리면(제목 바로 뒤) 배치 대조가 잡는다."""
        orig = fd.build_toc

        def build(*a, **k):
            with mock.patch.object(fd, "want_lead", lambda f, r: 0):
                return orig(*a, **k)
        rec, _ = self.run_front(patch={"build_toc": build}, cover=False)
        self.assertFalse(rec["ok"])
        self.assertIn("항목 배치가 다르다", rec["error"])

    def test_cover_only(self):
        rec, fake = self.run_front(toc=False)
        self.assertTrue(rec["ok"], rec.get("error"))
        self.assertFalse([c for c in fake.log if c[0] == "MakeContents"])
        self.assertEqual(self.entries_of(fake.docs["결과.hwpx"]), {"목차": [], "표목차": [], "그림목차": []})

    def test_page_mismatch_not_saved(self):
        rec, fake = self.run_front(fake_kw={})
        self.assertTrue(rec["ok"])
        FakeHwp.contents_page_shift = 1
        try:
            self.out = self.tmp / "out" / "결과3.hwpx"
            rec, fake = self.run_front()
        finally:
            FakeHwp.contents_page_shift = 0
        self.assertFalse(rec["ok"])
        self.assertIn("목차 쪽이 본문 제목 인쇄 쪽과 다르다", rec["error"])
        self.assertFalse(self.out.exists())
        self.assertTrue(any("쪽이 개체 문단 인쇄 쪽과 다른 곳" in w for w in rec["warnings"]))

    def split(self, n, **kw):
        self.addCleanup(setattr, FakeHwp, "table_split_pages", 0)
        FakeHwp.table_split_pages = n
        return self.run_front(**kw)

    def pages_of(self, x, key):
        dd = fd.read_doc(x)
        return [pg for _, _, pg in fd.entries(dd["front"], fd.toc_regions(dd["front"])[key])]

    def test_table_start_page(self):
        """쪽을 넘는 표 — 한/글은 끝나는 쪽을 적지만 표목차는 첫 칸(시작) 쪽으로 바로잡는다(P-181). 그림·제목 목차는 그대로."""
        rec0, fake0 = self.run_front()
        want = self.pages_of(fake0.docs["결과.hwpx"], "표목차")
        self.assertEqual(rec0["table_pages"]["fixed"], 0)
        self.out = self.tmp / "out" / "결과2.hwpx"
        rec, fake = self.split(12)                                 # 두 자리로 늘었다가 한 자리로
        self.assertTrue(rec["ok"], rec.get("error"))
        x = fake.docs["결과2.hwpx"]
        self.assertEqual(self.pages_of(x, "표목차"), want)
        self.assertEqual((rec["table_pages"]["fixed"], rec["table_pages"]["unread"]), (1, 0))
        self.assertEqual(rec["table_pages"]["sample"][0][1:], (str(int(want[0]) + 12), want[0]))
        self.assertEqual(self.entries_of(x), self.entries_of(fake0.docs["결과.hwpx"]))
        self.assertEqual(self.pages_of(x, "목차"), self.pages_of(fake0.docs["결과.hwpx"], "목차"))
        d = fd.read_doc(x)
        self.assertEqual({d["front"][i]["style"] for i, _, _ in fd.entries(d["front"], fd.toc_regions(d["front"])["표목차"])},
                         {"11_표지_목차"})

    def test_table_start_page_not_fixed_not_saved(self):
        rec, fake = self.split(1, patch={"fix_entry_pages": lambda *a: []})
        self.assertFalse(rec["ok"])
        self.assertIn("표목차 쪽이 표 시작 쪽과 다르다", rec["error"])
        self.assertFalse(self.out.exists())

    def test_table_start_page_unread_warns(self):
        for kw, what in (({"patch": {"caption_tables": lambda x: ([], 0)}}, "본문 표 캡션"),):
            rec, fake = self.split(1, **kw)
            self.assertTrue(rec["ok"], rec.get("error"))            # 맞출 수 없으면 한/글이 적은 쪽 그대로 + 경고
            self.assertTrue(any("표 시작 쪽을 읽지 못한" in w and what in w for w in rec["warnings"]))
        self.out = self.tmp / "out" / "결과4.hwpx"

        def fail(s, c):
            raise RuntimeError("칸")
        with mock.patch.object(fd.fe, "enter_table", fail):
            rec, fake = self.split(1)
        self.assertTrue(rec["ok"], rec.get("error"))
        self.assertEqual(rec["table_pages"]["unread"], 1)
        self.assertTrue(any("1곳" in w for w in rec["warnings"]))

    def test_entry_shape_refused(self):
        front = [{"i": 0, "text": "표  목  차"}, {"i": 1, "text": "표 1 가\t3 "}]
        with self.assertRaises(fd.FrontError):
            fd.fix_entry_pages(None, front, (0, 1), [2])

    def test_cover_shifts_numbers_not_saved(self):
        """본문에 '새 번호로 시작'이 없으면 표지 그림이 그림 번호를 민다 — 캡션 대조로 저장하지 않는다."""
        rec, _ = self.run_front(target=doc(front_part(), body_part(newnum=False)), toc=False)
        self.assertFalse(rec["ok"])
        self.assertIn("캡션이 바뀌었다", rec["error"])
        self.assertFalse(self.out.exists())

    def test_style_skipped_not_saved(self):
        rec, _ = self.run_front(patch={"style_range": lambda *a, **k: None})
        self.assertFalse(rec["ok"])
        self.assertIn("항목 스타일", rec["error"])
        self.assertFalse(self.out.exists())

    def test_junk_kept_not_saved(self):
        rec, _ = self.run_front(patch={"is_junk": lambda t: False}, cover=False)
        self.assertFalse(rec["ok"])
        self.assertIn("항목이 본문 캡션과 다르다", rec["error"])

    def test_type0_fails(self):
        with self.assertRaises(fd.FrontError):
            self.run_front(patch={"MAKE_TYPE": 0}, cover=False)

    def test_cover_source_without_picture(self):
        with self.assertRaises(fd.SpecError):
            self.run_front(docs={"표지.hwpx": TARGET})

    def test_front_change_detected(self):
        """목차 영역 밖 앞부분이 바뀌면(여기서는 빈 문단 하나를 더 지움) 저장하지 않는다."""
        orig = fd.build_toc

        def build(s, idx, key, make, head):
            r = orig(s, idx, key, make, head)
            if key == "목차":
                dd = fd.read_doc(s.s.export_hwpml())
                t, end = fd.toc_regions(dd["front"])[key]
                fd.delete_roots(s, [end], len(dd["front"]))                       # 표 목차 앞 빈 문단
            return r
        rec, _ = self.run_front(patch={"build_toc": build}, cover=False)
        self.assertFalse(rec["ok"])
        self.assertIn("앞부분(목차 항목·표지 표 밖)이 바뀌었다", rec["error"])


class TestMain(unittest.TestCase):
    def test_preconditions(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        t = tmp / "대상.hwpx"
        t.write_bytes(DRM)
        (tmp / "있음.hwpx").write_bytes(DRM)
        cases = ([str(t), "--out", str(tmp / "있음.hwpx")],                      # 출력 있음
                 [str(t), "--out", str(t)],                                        # 출력 = 대상
                 [str(t), "--out", str(tmp / "a.hwpx"), "--no-toc"],               # 할 일 없음
                 [str(t), "--out", str(tmp / "a.docx")],
                 [str(tmp / "없음.hwpx"), "--out", str(tmp / "a.hwpx")],
                 [str(t), "--out", str(tmp / "a.hwpx"), "--cover", str(tmp / "없음.hwpx")])
        for argv in cases:
            with self.subTest(argv=argv), mock.patch("builtins.print"):
                self.assertEqual(fd.main(argv), 2)
        (tmp / "b.cover_pack.hwpx").write_bytes(DRM)                               # 지난 꾸러미 — 지우지 않고 거절
        with mock.patch("builtins.print"):
            self.assertEqual(fd.main([str(t), "--out", str(tmp / "b.hwpx"), "--cover", str(t)]), 2)
        self.assertTrue((tmp / "b.cover_pack.hwpx").exists())
        with mock.patch("builtins.print"), self.assertRaises(SystemExit):              # 보호 정책은 두 값만
            fd.main([str(t), "--out", str(tmp / "c.hwpx"), "--protection", "none"])

    def test_relative_paths_from_project_root(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        (tmp / "d").mkdir()
        (tmp / "d" / "대상.hwpx").write_bytes(DRM)
        (tmp / "d" / "있음.hwpx").write_bytes(DRM)
        with mock.patch("builtins.print"):                                       # 프로젝트 기준 상대 경로 — 출력 있음으로 거절
            self.assertEqual(fd.main(["d/대상.hwpx", "--out", "d/있음.hwpx", "--project-root", str(tmp),
                                      "--report", "d/r.md"]), 2)
        self.assertTrue((tmp / "d" / "r.md").is_file())


if __name__ == "__main__":
    unittest.main()
