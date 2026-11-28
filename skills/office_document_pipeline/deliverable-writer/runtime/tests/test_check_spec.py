"""check_spec — 명세의 공통 장 제목·캡션 표기·일자·참조를 본다(가짜 명세, 과제 값 없음)."""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import check_spec as cs  # noqa: E402

HEAD = {"template": "t.hwpx", "out": "o.hwpx", "figure_frame": {"margin_lr": 25},
        "keys": {"{{문서명}}": "보기 문서", "{{발행일자}}": ["2025.01.02"]}}


def spec(body, head=None):
    return "# 명세 메모\n\n```json\n%s\n```\n%s\n" % (json.dumps(head or HEAD, ensure_ascii=False), body)


GOOD = """# 개요
## 적용범위
표: 적용범위 식별
| 항목 | 값 |
|---|---|
| 가 | 나 |
## 체계 개요
![구성도](a.png "80x40")
{{그림:구성도}} 와 {{표:적용범위 식별}}, {{절:체계 개요}} 참조.
# 관련 문서
## 정부문서
표: 정부문서
| 번호 | 문서 |
|---|---|
## 비정부문서
표: 비정부문서
| 번호 | 문서 |
|---|---|
"""


def checks(rep, kind="warnings"):
    return [r["check"] for r in rep[kind]]


class TestCheckSpec(unittest.TestCase):
    def test_good_spec_clean(self):
        rep = cs.check_text(spec(GOOD))
        self.assertEqual(rep["errors"], [])
        self.assertEqual(rep["warnings"], [])
        self.assertEqual(rep["info"], {"headings": 6, "tables": 3, "figures": 1, "need": 0})

    def test_variants(self):
        body = GOOD.replace("# 개요", "# 개 요").replace("# 관련 문서", "# 관련문서").replace("표: 적용범위 식별", "표: 적용범위식별")
        body = body.replace("{{표:적용범위 식별}}", "{{표:적용범위식별}}").replace("## 체계 개요", "## 체계개요").replace("{{절:체계 개요}}", "{{절:체계개요}}")
        rep = cs.check_text(spec(body))
        self.assertEqual(rep["errors"], [])
        w = checks(rep)
        self.assertEqual(w.count("장 제목 표기"), 2)
        self.assertIn("절 제목 표기", w)
        self.assertIn("캡션 표기", w)

    def test_paired_caption_under_wrong_heading_and_duplicate(self):
        body = GOOD.replace("## 비정부문서\n표: 비정부문서", "## 비정부문서\n표: 정부문서")
        rep = cs.check_text(spec(body))
        self.assertIn("같은 캡션 글자가 여러 번", checks(rep, "errors"))
        self.assertIn("절 제목과 어긋난 캡션", checks(rep))

    def test_dangling_reference(self):
        rep = cs.check_text(spec(GOOD + "\n{{표:없는 표}} 와 {{절쪽:없는 절}}\n"))
        refs = [r["ref"] for r in rep["errors"] if r["check"] == "없는 대상을 가리키는 참조"]
        self.assertEqual(refs, ["{{표:없는 표}}", "{{절쪽:없는 절}}"])

    def test_dates_with_trailing_period(self):
        head = dict(HEAD, keys={"{{발행일자}}": ["2025.01.02", "2025.03.04."], "{{판}}": "2025.10."})
        rep = cs.check_text(spec(GOOD + "\n시행 2025.05.06. 부터\n", head))
        got = sorted(r["text"] for r in rep["warnings"] if r["check"] == "끝 마침표 일자")
        self.assertEqual(got, ["2025.03.04.", "2025.05.06.", "2025.10."])
        rules = cs.load_rules()
        rules["date_trailing_period"] = True
        self.assertNotIn("끝 마침표 일자", checks(cs.check_text(spec(GOOD, head), rules)))

    def test_missing_head_and_figure_frame(self):
        rep = cs.check_text("# 개요\n본문\n")
        self.assertEqual(checks(rep, "errors"), ["json 머리"])
        head = {k: v for k, v in HEAD.items() if k != "figure_frame"}
        self.assertIn("figure_frame 없음", checks(cs.check_text(spec(GOOD, head))))

    def test_slots_comments_and_need_lines(self):
        body = GOOD + "\n> 작성 안내: 채운다\n장비 <장비명> 와 칸<br>줄, 제목 < 세부 성적 >\n<!-- {{표:주석 안 참조}} -->\n"
        rep = cs.check_text(spec(body))
        self.assertEqual(rep["info"]["need"], 1)
        self.assertEqual([r["text"] for r in rep["warnings"] if r["check"] == "채우지 않은 자리"], ["<장비명>"])
        self.assertEqual(rep["errors"], [])                  # 주석 안 참조는 보지 않는다

    def test_rules_file_overrides(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "r.json")
            with open(p, "w", encoding="utf-8") as f:
                json.dump({"chapter_titles": {"1": "개 요"}}, f, ensure_ascii=False)
            rules = cs.load_rules(p)
        body = GOOD.replace("# 개요", "# 개 요")
        self.assertNotIn("장 제목 표기", checks(cs.check_text(spec(body), rules)))

    def test_cli_exit_codes(self):
        with tempfile.TemporaryDirectory() as d:
            ok, bad = os.path.join(d, "ok.md"), os.path.join(d, "bad.md")
            with open(ok, "w", encoding="utf-8") as f:
                f.write(spec(GOOD))
            with open(bad, "w", encoding="utf-8") as f:
                f.write(spec(GOOD + "{{그림:없음}}\n"))
            self.assertEqual(cs.main([ok, "--quiet"]), 0)
            self.assertEqual(cs.main([bad, "--quiet"]), 1)
            self.assertEqual(cs.main([os.path.join(d, "none.md"), "--quiet"]), 2)


if __name__ == "__main__":
    unittest.main()
