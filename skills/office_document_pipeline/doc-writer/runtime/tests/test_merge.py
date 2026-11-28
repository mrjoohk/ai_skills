"""merge_doc — 한/글 없이 부분 목록·범위·넣은 범위 판정을 시험한다(drmHWP D-120, P-168)."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import merge_doc as md  # noqa: E402

H = "COMSAF 개요 %d"


def h(level, text):
    return ("text", H % level, text.replace(" ", ""))


def p(text):
    return ("text", "03_본문_내용", text.replace(" ", ""))


PART = {"file": "output_docs/x/D5.hwpx", "start": {"text": "가 SW", "level": 2},
        "end": {"text": "나 SW", "level": 2}, "page_before": False}


class LoadParts(unittest.TestCase):
    def test_ok(self):
        got = md.load_parts(json.dumps({"parts": [PART, dict(PART, end=None, page_before=True)]}))
        self.assertEqual(len(got), 2)
        self.assertIsNone(got[1]["end"])
        self.assertTrue(got[1]["page_before"])

    def test_bad(self):
        for bad in ({}, {"parts": []}, {"parts": [dict(PART, file="a.hwp")]},
                    {"parts": [dict(PART, file="../a.hwpx")]}, {"parts": [dict(PART, start={"text": "", "level": 2})]},
                    {"parts": [dict(PART, end={"text": "나", "level": 9})]}):
            with self.assertRaises(md.SpecError):
                md.load_parts(json.dumps(bad))
        with self.assertRaises(md.SpecError):
            md.load_parts("{")


class LoadFrame(unittest.TestCase):                                     # P-174 부분 목록의 그림 틀
    def test_frame(self):
        self.assertIsNone(md.load_frame(json.dumps({"parts": [PART]})))
        self.assertEqual(md.load_frame(json.dumps({"parts": [PART], "figure_frame": {"margin_lr": 25, "caption_full": True}})),
                         {"margin_lr": 25, "caption_full": True})
        for bad in ({"margin_lr": -1}, {"caption_full": 1}, {"z": 1}):
            with self.subTest(bad=bad):
                with self.assertRaises(md.SpecError):
                    md.load_frame(json.dumps({"parts": [PART], "figure_frame": bad}))


class Ranges(unittest.TestCase):
    rows = [h(1, "개 요"), p("글"), h(1, "상세"), h(2, "가 SW"), p("가 내용"), h(3, "가 CSC"), h(4, "가 SW"),
            h(2, "나 SW"), p("나 내용")]

    def test_range(self):
        self.assertEqual(md.part_range(self.rows, PART), (3, 7))
        self.assertEqual(md.part_range(self.rows, dict(PART, end=None)), (3, len(self.rows)))

    def test_level_matters(self):
        # 같은 글자라도 수준이 다르면 다른 제목(4장 SW 이름 = 5장 SW 이름)
        self.assertEqual(md.find_heading(self.rows, {"text": "가 SW", "level": 4}), [6])

    def test_missing_or_double(self):
        with self.assertRaises(md.SpecError):
            md.part_range(self.rows, dict(PART, start={"text": "없음", "level": 2}))
        rows = self.rows + [h(2, "가 SW")]
        with self.assertRaises(md.SpecError):
            md.part_range(rows, PART)

    def test_inserted_span(self):
        # 넣은 범위: 표지 글·개요(감싸는 제목)·상세(감싸는 제목)·가 SW·내용·나 SW(꼬리)·빈 문단
        rows = [p("앞"), p("표지"), h(1, "개 요"), h(1, "상세"), h(2, "가 SW"), p("새 내용"), h(2, "나 SW"), ("empty", None, ""),
                p("뒤")]
        self.assertEqual(md.inserted_span(rows, 1, 7, PART), (4, 6))
        with self.assertRaises(md.SpecError):
            md.inserted_span(rows, 1, 4, PART)                 # 꼬리 제목이 넣은 범위 밖

    def test_splice_and_counts(self):
        self.assertEqual(md.splice([1, 2, 3, 4], 1, 3, [9]), [1, 9, 4])
        rows = [("table", "s", ""), p("a"), ("table", "s", "")]
        self.assertEqual(md.kind_count(rows, "table", 0, 2), 1)

    def test_caption_order(self):
        self.assertEqual(md.caption_order([("그림", 1, "a"), ("표", 1, "b"), ("그림", 2, "c")]), [])
        self.assertTrue(md.caption_order([("그림", 1, "a"), ("그림", 1, "c")]))


class Parser(unittest.TestCase):
    def test_args(self):
        a = md.build_parser().parse_args(["t.hwpx", "--parts", "p.json", "--out", "o.hwpx"])
        self.assertEqual((a.protection, a.timeout), ("required", 1800))


if __name__ == "__main__":
    unittest.main()
