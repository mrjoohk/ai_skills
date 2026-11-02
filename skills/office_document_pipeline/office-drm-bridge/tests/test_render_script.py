# -*- coding: utf-8 -*-
"""render_office_doc.py (doc-writer office-reader) 시험 — 가짜 COM, Office 없이.

    python3 -m unittest discover -s .claude/skills/office-drm-bridge/tests -v
"""
import io
import json
import os
import shutil
import struct
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(HERE, "..", "..", "doc-writer", "backends", "office-reader", "scripts")
sys.path.insert(0, os.path.abspath(SCRIPTS))
import render_office_doc as rnd  # noqa: E402


def fake_png(w, h):
    return b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + struct.pack(">II", w, h) + b"\x08\x02\x00\x00\x00"


def read_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


class Coll:
    def __init__(self, items):
        self.items = items
        self.Count = len(items)

    def __call__(self, i=None):
        if i is None:
            return self
        return self.items[i - 1]


class Slide:
    def __init__(self, log, fail=False):
        self.log, self.fail = log, fail

    def Export(self, path, flt, w, h):
        self.log.append(("export", os.path.basename(path), flt, w, h))
        if self.fail:
            raise RuntimeError("내보내기 막힘")
        with open(path, "wb") as f:
            f.write(fake_png(w, h))


class Pres:
    def __init__(self, log, n, fail=False):
        self.Slides = Coll([Slide(log, fail) for _ in range(n)])
        self.PageSetup = type("PS", (), {"SlideWidth": 960.0, "SlideHeight": 540.0})()
        self.log = log

    def Close(self):
        self.log.append(("close",))


class PptApp:
    def __init__(self, log, n=3, fail=False):
        self.log = log
        self.Presentations = type("P", (), {"Open": lambda s, path, ro, untitled, win: (log.append(("open", ro, win)) or Pres(log, n, fail))})()

    def Quit(self):
        self.log.append(("quit",))


class Page:
    EnhMetaFileBits = b"\x01\x00\x00\x00" + b"\x00" * 36 + b" EMF" + b"\x00" * 20


class WordApp:
    def __init__(self, log, n=2):
        self.log = log
        pane = type("Pane", (), {"Pages": Coll([Page() for _ in range(n)])})()
        win = type("Win", (), {"View": type("V", (), {"Type": 1})(), "Panes": Coll([pane])})()
        doc = type("Doc", (), {"ActiveWindow": win, "Repaginate": lambda s: log.append(("repaginate",)),
                               "Close": lambda s, save: log.append(("close", save))})()
        self.Documents = type("D", (), {"Open": lambda s, *a: (log.append(("open",) + a[1:3])) or doc})()
        self.win = win

    def Quit(self, *a):
        self.log.append(("quit",))


class Chart:
    def __init__(self, log):
        self.log = log

    def Export(self, path, flt):
        self.log.append(("chart", os.path.basename(path)))
        with open(path, "wb") as f:
            f.write(fake_png(600, 400))


class ExcelApp:
    def __init__(self, log):
        self.log = log
        co = lambda: Coll([type("CO", (), {"Chart": Chart(log)})(), type("CO", (), {"Chart": Chart(log)})()])
        ws1 = type("WS", (), {"ChartObjects": lambda s, k=None: co() if k is None else co()(k)})()
        ws2 = type("WS", (), {"ChartObjects": lambda s, k=None: Coll([]) if k is None else None})()
        wb = type("WB", (), {"Worksheets": Coll([ws1, ws2]), "Charts": Coll([Chart(log)]),
                             "Close": lambda s, save: log.append(("close", save))})()
        self.Workbooks = type("W", (), {"Open": lambda s, *a: (log.append(("open", a[2]))) or wb})()

    def Quit(self):
        self.log.append(("quit",))


class Base(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="render_t_")
        self.log = []
        for name in ("deck.pptx", "doc.docx", "book.xlsx"):
            with open(os.path.join(self.td, name), "wb") as f:
                f.write(b"BMS DocuRay....")
        patcher = mock.patch.object(rnd.rod, "powerpoint_window_open", lambda: False)
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        shutil.rmtree(self.td, ignore_errors=True)

    def run_tool(self, name, app, *extra):
        out = os.path.join(self.td, "out")
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = rnd.main([os.path.join(self.td, name), "--out-dir=" + out] + list(extra), create=lambda progid: app)
        return rc, out, buf.getvalue()


class TestRender(Base):
    def test_powerpoint_all_slides_aspect(self):
        rc, out, text = self.run_tool("deck.pptx", PptApp(self.log), "--width=1600")
        self.assertEqual(rc, 0, text)
        self.assertEqual(sorted(os.listdir(out)), ["render.json", "slide_001.png", "slide_002.png", "slide_003.png"])
        self.assertIn(("export", "slide_001.png", "PNG", 1600, 900), self.log)
        self.assertIn(("open", -1, 0), self.log)                   # 읽기 전용, 창 없이
        self.assertEqual(self.log[-2:], [("close",), ("quit",)])
        meta = read_json(os.path.join(out, "render.json"))
        self.assertEqual([(i["index"], i["width"], i["height"]) for i in meta["items"]], [(1, 1600, 900), (2, 1600, 900), (3, 1600, 900)])
        self.assertIn("DONE", text)

    def test_pages_selection_and_out_of_range(self):
        rc, out, text = self.run_tool("deck.pptx", PptApp(self.log), "--pages=2,3-9")
        self.assertEqual(rc, 0)
        self.assertEqual(sorted(n for n in os.listdir(out) if n.endswith(".png")), ["slide_002.png", "slide_003.png"])
        self.assertIn("경고", text)

    def test_export_failure_reports_and_closes(self):
        rc, out, text = self.run_tool("deck.pptx", PptApp(self.log, fail=True))
        self.assertEqual(rc, 1)
        self.assertIn("FAILED", text)
        self.assertIn("우회", text)
        self.assertIn(("quit",), self.log)

    def test_word_pages_emf_and_print_view(self):
        app = WordApp(self.log)
        with mock.patch.object(rnd, "emf_to_png", lambda emf, png, w: "Pillow 없음"):   # 변환은 Windows 에서만 — 여기서는 EMF 만
            rc, out, text = self.run_tool("doc.docx", app)
        self.assertEqual(rc, 0, text)
        self.assertEqual(app.win.View.Type, rnd.WD_PRINT_VIEW)
        self.assertEqual(sorted(os.listdir(out)), ["page_001.emf", "page_002.emf", "render.json"])
        self.assertIn(("open", False, True), self.log)               # ConfirmConversions=False, ReadOnly=True
        self.assertEqual(text.count("PNG 변환 실패"), 1)

    def test_excel_charts_in_order(self):
        rc, out, text = self.run_tool("book.xlsx", ExcelApp(self.log))
        self.assertEqual(rc, 0, text)
        self.assertEqual(sorted(n for n in os.listdir(out) if n.endswith(".png")),
                         ["chart_001.png", "chart_002.png", "chart_003.png"])
        meta = read_json(os.path.join(out, "render.json"))
        self.assertEqual([i["sheet_index"] for i in meta["items"]], [1, 1, 0])
        self.assertIn(("open", True), self.log)                       # ReadOnly
        self.assertIn(("close", False), self.log)


class FakeEmf:
    """Pillow 의 WmfStubImageFile 흉내 — _inch 가 판마다 다르다(10+ 짝, 이전 수 하나)."""
    def __init__(self, inch, log):
        self._inch, self.log = inch, log
        self.info = {"wmf_bbox": (0, 0, 2000, 1000)}

    def load(self, dpi=None):
        self.log.append(("load", dpi))

    def convert(self, mode):
        return self

    def save(self, path, fmt):
        with open(path, "wb") as f:
            f.write(fake_png(1, 1))


class TestEmfToPng(unittest.TestCase):
    """실측(P-039)에서 Pillow 12 의 _inch 가 짝이라 PNG 변환이 'tuple / float' 로 실패했다."""
    def run_with(self, inch):
        log = []
        fake_pil = type(sys)("PIL")
        fake_pil.Image = type("Image", (), {"open": staticmethod(lambda p: FakeEmf(inch, log))})
        td = tempfile.mkdtemp(prefix="emf_t_")
        self.addCleanup(shutil.rmtree, td, True)
        with mock.patch.dict(sys.modules, {"PIL": fake_pil}):
            why = rnd.emf_to_png(os.path.join(td, "a.emf"), os.path.join(td, "a.png"), 1600)
        return why, log

    def test_tuple_inch(self):
        why, log = self.run_with((1000.0, 1000.0))
        self.assertIsNone(why)
        self.assertEqual(log, [("load", 800)])          # 1600 px = 2000 단위 × dpi / 1000

    def test_scalar_inch(self):
        why, log = self.run_with(1000)
        self.assertIsNone(why)
        self.assertEqual(log, [("load", 800)])


class TestNegative(Base):
    def test_existing_out_dir_refused(self):
        os.makedirs(os.path.join(self.td, "out"))
        rc, _, text = self.run_tool("deck.pptx", PptApp(self.log))
        self.assertEqual(rc, 2)
        self.assertEqual(self.log, [])                                # 앱을 띄우지 않는다

    def test_bad_pages_and_width(self):
        for extra in (["--pages=1, 2"], ["--pages=0"], ["--pages=3-1"], ["--width=100"], ["--width=9000"]):
            rc, out, _ = self.run_tool("deck.pptx", PptApp(self.log), *extra)
            self.assertEqual(rc, 2, extra)
            self.assertFalse(os.path.exists(out))

    def test_powerpoint_window_open_refused(self):
        with mock.patch.object(rnd.rod, "powerpoint_window_open", lambda: True):
            rc, _, text = self.run_tool("deck.pptx", PptApp(self.log))
        self.assertEqual(rc, 1)
        self.assertEqual(self.log, [])

    def test_unknown_extension(self):
        with open(os.path.join(self.td, "x.txt"), "w") as f:
            f.write("x")
        rc, _, _ = self.run_tool("x.txt", PptApp(self.log))
        self.assertEqual(rc, 1)

    def test_nothing_exported_is_failure(self):
        rc, _, text = self.run_tool("deck.pptx", PptApp(self.log, n=0))
        self.assertEqual(rc, 1)
        self.assertIn("내보낸 그림이 없다", text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
