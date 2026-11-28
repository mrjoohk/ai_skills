"""check_pdf — 쪽 글자로 목차 쪽·남은 자리표시·빈 쪽·캡션을 견준다(가짜 쪽 글자, 과제 값 없음)."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import check_pdf as cp  # noqa: E402

DOTS = "·" * 20


def doc(toc_lines, body_pages, front_pages=("표지 문서 제목", "개정 이력 2025.01.02 2025.02.03")):
    """앞부분(표지·이력) + 목차 1쪽 + 본문 쪽. 본문 쪽 머리에 '- n -' 쪽 번호를 단다."""
    pages = list(front_pages) + ["목 차\n" + "\n".join(toc_lines)]
    for n, body in enumerate(body_pages, 1):
        pages.append("문서 머리\n- %d -\n%s" % (n, body))
    return pages


class TestTocPages(unittest.TestCase):
    def base(self):
        toc = ["1. 개 요 %s1" % DOTS, "1.1. 범위 %s1" % DOTS, "2. 관련 문서 %s2" % DOTS,
               "표 1 범위 식별 %s1" % DOTS, "표 2 관련 기관 %s2" % DOTS, "그림 1 구성도 %s3" % DOTS]
        body = ["1. 개\n요\n1.1. 범위\n표\n 1 범위\n식별\n칸 글자",
                "2. 관련\n문서\n표 2 관련 기관\n칸",
                "그림 1 구성도\n설명 문단"]
        return toc, body

    def test_all_match_and_front_found(self):
        toc, body = self.base()
        rep = cp.check_texts(doc(toc, body))
        self.assertEqual(rep["front"], 3)
        self.assertEqual(rep["toc_ok"], {"제목": 3, "표": 2, "그림": 1})
        self.assertEqual(rep["errors"], [])

    def test_wrong_table_page_is_error_with_shift(self):
        toc, body = self.base()
        toc[4] = "표 2 관련 기관 %s3" % DOTS                    # 실제는 2쪽
        rep = cp.check_texts(doc(toc, body))
        self.assertEqual(rep["toc_bad"], {"표": 1})
        self.assertEqual(rep["toc_bad_shift"], {"표 +1": 1})
        e = [x for x in rep["errors"] if x["check"] == "목차 쪽이 실제와 다름"][0]
        self.assertEqual((e["item"], e["toc_page"], e["real_page"]), ("표 2", 3, 2))

    def test_page_number_line_does_not_glue_to_chapter_number(self):
        """'- 7 -' 다음 줄의 '2. 관련 문서' 가 '72.관련문서' 로 붙으면 장 제목을 못 찾는다(실제 PDF 에서 겪음)."""
        toc, body = self.base()
        rep = cp.check_texts(doc(toc, body))
        self.assertNotIn("제목 2", [e.get("item") for e in rep["errors"]])

    def test_split_caption_tail_digit_kept(self):
        """캡션 끝 '1' 이 따로 줄에 있어도(그림 31 객체 / 삭제 / 1) 쪽 번호로 지우지 않는다."""
        toc = ["1. 사용 %s1" % DOTS, "그림 31 객체 삭제 1 %s1" % DOTS, "그림 32 객체 삭제 2 %s2" % DOTS]
        body = ["1. 사용\n문단\n그림\n 31 객체\n삭제\n 1\n4) 다음 단계\n5) 끝", "그림 32 객체\n삭제\n 2\n문단"]
        rep = cp.check_texts(doc(toc, body))
        self.assertEqual(rep["toc_ok"].get("그림"), 2, rep["errors"])

    def test_heading_not_matched_from_summary_table_number(self):
        """요약표 칸의 같은 번호('3.2' 만 있는 줄)를 제목으로 잡지 않는다 — 못 찾음으로 보고."""
        toc = ["1. 개요 %s1" % DOTS, "1.1. 범위 %s1" % DOTS, "1.2. 특성 요구사항 %s2" % DOTS]
        body = ["1. 개요\n1.1. 범위\n1.2\n표 칸", "다른 쪽 글"]
        rep = cp.check_texts(doc(toc, body))
        self.assertIn({"check": "목차 항목을 본문에서 못 찾음", "item": "제목 1.2", "title": "특성 요구사항", "toc_page": 2},
                      rep["errors"])

    def test_leftovers_blank_page_and_dates(self):
        toc, body = self.base()
        body = body + ["", "본문 {{과제명}} 그리고 ※ 작성 필요: 보류"]
        front = ("표지", "개정 이력 2025.01.02 2025.02.03.")
        rep = cp.check_texts(doc(toc, body, front), has_img=None)
        checks = [e["check"] for e in rep["errors"]]
        self.assertIn("남은 자리표시 {{…}}", checks)
        self.assertIn("'작성 필요' 표지", checks)
        self.assertIn("글자 없는 쪽", [w["check"] for w in rep["warnings"]])
        self.assertEqual(rep["front_dates"], {"마침표 없음": 1, "끝 마침표": 1})
        self.assertIn("앞부분 일자 끝 마침표 꼴 섞임", [w["check"] for w in rep["warnings"]])

    def test_explicit_front(self):
        toc, body = self.base()
        rep = cp.check_texts(doc(toc, body), front=3)
        self.assertEqual(rep["front"], 3)
        self.assertEqual(rep["errors"], [])

    def test_protected_pdf_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "a.pdf")
            with open(p, "wb") as f:
                f.write(b"BMS DocuRay" + b"\0" * 40)
            self.assertEqual(cp.main([p, "--quiet"]), 2)


if __name__ == "__main__":
    unittest.main()
