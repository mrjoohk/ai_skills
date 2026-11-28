"""new_spec — 공통 템플릿 + 문서 종류 + 과제 값 → 시작 명세(보기 과제 값, 실제 과제 값 없음)."""
import datetime
import json
import os
import re
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import new_spec as ns  # noqa: E402
import check_spec as cs  # noqa: E402

TEMPLATES = os.path.join(HERE, "..", "..", "templates")
TODAY = datetime.date(2025, 1, 2)


def facts():
    with open(os.path.join(TEMPLATES, "project_facts.example.json"), encoding="utf-8") as f:
        return json.load(f)


def head(text):
    return json.loads(re.search(r"```json[ \t]*\r?\n(.*?)\r?\n```", text, re.S).group(1))


class TestNewSpec(unittest.TestCase):
    def test_srs_spec_passes_check_spec(self):
        text, left, out = ns.new_spec(facts(), "SRS", today=TODAY, type_templates=False)     # 공통부만 — 종류 템플릿의 <자리> 경고는 따로 본다
        self.assertEqual(left, [])
        self.assertEqual(out, "output_docs/SRS/SRS_spec.md")
        rep = cs.check_text(text)
        self.assertEqual(rep["errors"], [])
        self.assertEqual([w for w in rep["warnings"] if w["check"] != "빈 keys 값"], [])

    def test_head_keys_slots_and_dates(self):
        f = facts()
        f["documents"]["SRS"]["revision"] = [["2025.03.04.", "Ver 1.0", "신규 작성", ""], ["2025.05.06.", "Ver 1.1", "개정", ""]]
        h = head(ns.new_spec(f, "SRS", today=TODAY)[0])
        k = h["keys"]
        self.assertEqual(list(k), ns.KEY_ORDER)
        self.assertEqual(k["{{문서번호}}"], "XX00000000SRS")
        self.assertEqual(k["{{발행일자}}"], ["2025.03.04", "2025.03.04", "2025.05.06"])      # 표지 + 이력서 두 자리, 끝 마침표 뗌
        self.assertEqual(len(k["{{결재일자}}"]), 4)
        self.assertEqual(k["{{결재일자}}"][0], "2025. 03.")                                 # 결재란 꼴은 그대로
        self.assertEqual(h["revision"]["rows"][1][0], "2025.05.06")
        self.assertNotIn("front", h)
        self.assertEqual(h["figure_frame"]["margin_lr"], 25)
        self.assertEqual(h["out"], "output_docs/SRS/SRS_소프트웨어요구사항명세서.hwpx")

    def test_common_part_is_the_same_for_every_type(self):
        """1장의 적용범위·체계 개발 개요·관련 기관 표는 문서 종류가 달라도 같은 줄이다(문제 G). 2장은 only 거름으로 문서마다 다르다."""
        def common(t):
            text = ns.new_spec(facts(), t, today=TODAY, type_templates=False)[0]
            body = text.split("```", 2)[2].split("# 관련 문서")[0]
            return [ln for ln in body.split("\n") if ln.startswith("|") and "{{절:" not in ln]
        self.assertEqual(common("SRS"), common("SUM"))

    def test_only_filter_and_test_doc_headings(self):
        sss = ns.new_spec(facts(), "SSS", today=TODAY)[0]
        sdd = ns.new_spec(facts(), "SDD", today=TODAY)[0]
        self.assertNotIn("XX00000000SRS", sss.split("# 관련 문서")[1])                     # SSS 는 SRS 를 인용하지 않는다
        self.assertIn("XX00000000SRS", sdd.split("# 관련 문서")[1])
        atd = ns.new_spec(facts(), "ATD", today=TODAY)[0]
        self.assertIn("## 시험대상품목 개요", atd)
        self.assertIn("### 시험절차서 식별자", atd)
        self.assertIn("## 정부문서", atd)                                                  # 2장 표기는 모든 문서가 같다(D-141)

    def test_ask_documents_need_an_answer_per_document(self):
        """과제 고유 문서(ask)는 문서마다 사용자에게 묻는다 — cite 에 있으면 넣고, 답이 없으면 넣지 않고 후보로 알린다."""
        srs = ns.new_spec(facts(), "SRS", today=TODAY)[0]                    # 보기 과제 값: SRS 는 cite ["YY0001"]
        self.assertIn("| 기타 문서 | YY0001 |", srs)
        self.assertNotIn("참조할 문서를 사용자에게 확인", srs)
        info = {}
        hrs = ns.new_spec(facts(), "HRS", today=TODAY, info=info)[0]        # HRS 는 답이 없다
        self.assertNotIn("| 기타 문서 | YY0001 |", hrs)
        self.assertEqual(info["asks"], ["YY0001"])
        self.assertIn("> 참조할 문서를 사용자에게 확인한다(documents.HRS.cite) — 후보: YY0001", hrs)
        f = facts()
        f["documents"]["HRS"] = {"cite": []}                                 # 묻고 '안 넣기'로 답함
        info = {}
        hrs = ns.new_spec(f, "HRS", today=TODAY, info=info)[0]
        self.assertEqual(info["asks"], [])
        self.assertNotIn("YY0001", hrs.split("# 관련 문서")[1])
        self.assertEqual(cs.check_text(hrs)["errors"], [])

    def test_missing_values_become_need_lines(self):
        f = facts()
        del f["development"]["history"]
        f["organizations"] = []
        text, left, _ = ns.new_spec(f, "STD", today=TODAY)
        self.assertIn("> development.history", text)
        self.assertIn("| 작성 필요 |  |  |  |", text)
        self.assertEqual(left, [])
        f["project"].pop("model_no")
        text, left, _ = ns.new_spec(f, "STD", today=TODAY)
        self.assertEqual(left, ["project.model_no"])
        self.assertIn("채우지 않은 과제 값", [e["check"] for e in cs.check_text(text)["errors"]])

    def test_document_override_and_unknown_type(self):
        f = facts()
        f["documents"]["SUM"] = {"name": "사용자지침서", "related_docs_columns": ["구분", "문서번호", "문서명", "발행처"]}
        text = ns.new_spec(f, "SUM", today=TODAY)[0]
        self.assertEqual(head(text)["keys"]["{{문서명}}"], "사용자지침서")
        self.assertIn("| 구분 | 문서번호 | 문서명 | 발행처 |", text)
        self.assertIn("| 훈령 및 지침 | - | 무기체계 소프트웨어 개발 및 관리 매뉴얼 | 방위사업청 |", text)
        with self.assertRaises(ns.FactsError):
            ns.new_spec(f, "XYZ")

    def test_type_templates_fill_identifier_and_body(self):
        """문서 종류 템플릿(SSS·SRS·HRS·SUM·ICD·SDD)이 있으면 식별자 절과 3장부터를 채운다 — 명세 검사 오류 0."""
        for t in ("SSS", "SRS", "HRS", "SUM", "ICD", "SDD"):
            text, left, _ = ns.new_spec(facts(), t, today=TODAY)
            self.assertEqual(left, [], t)
            self.assertNotIn("문서 종류 템플릿 templates/", text, t)               # 식별자 절이 작성 필요로 남지 않았다
            rep = cs.check_text(text)
            self.assertEqual(rep["errors"], [], (t, rep["errors"][:3]))
        sss = ns.new_spec(facts(), "SSS", today=TODAY)[0]
        self.assertIn("### 보기 통제기(BCU)", sss)                                   # 부체계마다 절(each)
        self.assertIn("### 보기 시현기(BDU)", sss)
        self.assertIn("| S-BGS-BDU-1 |", sss)
        self.assertIn("| 1 | BGS | Bogi System(보기 체계) |", sss)                    # 순번 칸(#)
        hrs = ns.new_spec(facts(), "HRS", today=TODAY)[0]
        self.assertNotIn("Use Case", hrs)
        self.assertIn("R-AAA-HFR-001", hrs)
        icd = ns.new_spec(facts(), "ICD", today=TODAY)[0]
        self.assertIn("| 보기 연동 체계 | EXT | 타 연동체계 |", icd)                         # =글자 고정 칸
        self.assertIn("| 체계 내 연동장비 | BCS | 상태 송신 CSC | STS |", icd)
        self.assertIn("### <메시지명>(IE-0000)", icd)
        sdd = ns.new_spec(facts(), "SDD", today=TODAY)[0]
        self.assertIn("# 시스템 형상항목의 구조설계", sdd)                                 # sdd-uml 4장 제목과 같다
        self.assertIn("## 보기 통제 소프트웨어", sdd)                                      # CSCI 마다 5장 절
        self.assertIn("| D-BGS-IEIR-001 |", sdd.replace("식별자 사례 | D-BGS", "| D-BGS"))
        stub = ns.new_spec(facts(), "STD", today=TODAY)[0]                         # 종류 템플릿이 없으면 장 뼈대
        self.assertIn("> 이 문서의 식별자 부여 규칙", stub)

    def test_each_without_items_gives_slots(self):
        f = facts()
        del f["subsystems"]
        text = ns.new_spec(f, "SSS", today=TODAY)[0]
        self.assertIn("> subsystems", text)
        self.assertIn("### <name>(<abbr>)", text)
        self.assertEqual(cs.check_text(text)["errors"], [])

    def test_blank_facts_make_a_template_without_project_values(self):
        with open(os.path.join(TEMPLATES, "project_facts.blank.json"), encoding="utf-8") as fh:
            blank = json.load(fh)
        ex = facts()
        words = {ex["project"][k] for k in ("title", "system", "system_code", "org")} | {"라마바", "가나다", "BCU"}
        for t in ("SSS", "SRS", "HRS", "SUM", "ICD", "SDD"):
            text, left, _ = ns.new_spec(blank, t, today=TODAY)
            self.assertEqual(left, [], t)
            self.assertEqual(cs.check_text(text)["errors"], [], t)
            for w in words:
                self.assertNotIn(w, text, (t, w))

    def test_need_lines_do_not_repeat_the_writer_prefix(self):
        """doc-writer 가 '>' 줄 앞에 '※ 작성 필요:' 를 붙이므로 명세의 '>' 줄은 그 말로 시작하지 않는다(P-212 실측 — 겹쳐 찍힘)."""
        for t in ("SSS", "SRS", "HRS", "SUM", "SDD", "ICD", "STD"):
            text = ns.new_spec(facts(), t, today=TODAY)[0]
            self.assertEqual([ln for ln in text.split("\n") if ln.startswith("> 작성 필요")], [], t)

    def test_template_body_has_no_straight_quotes(self):
        """한/글이 곧은 따옴표를 둥근 따옴표로 자동 고쳐 쓴 뒤 대조가 어긋난다(P-212 실측) — 템플릿 본문은 ‘ ’ “ ” 로 쓴다."""
        for name in [n for n in os.listdir(TEMPLATES) if n.endswith(".md")]:
            with open(os.path.join(TEMPLATES, name), encoding="utf-8") as fh:
                for no, ln in enumerate(fh, 1):
                    if ln.startswith("%%") or ln.lstrip().startswith("!["):
                        continue
                    self.assertNotIn("'", ln, (name, no))
                    self.assertNotIn('"', ln, (name, no))

    def test_template_has_no_project_words(self):
        names = [n for n in os.listdir(TEMPLATES) if n.endswith(".md")] + ["doc_types.json", "project_facts.blank.json"]
        self.assertGreaterEqual(len(names), 6)
        for name in names:
            with open(os.path.join(TEMPLATES, name), encoding="utf-8") as fh:
                t = fh.read()
            for word in ("LAH", "MUM-T", "LMV", "리얼타임", "한국항공", "CT2303"):
                self.assertNotIn(word, t, (name, word))

    def test_cli_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            fp = os.path.join(d, "facts.json")
            with open(fp, "w", encoding="utf-8") as fh:
                json.dump(facts(), fh, ensure_ascii=False)
            out = os.path.join(d, "SRS_spec.md")
            self.assertEqual(ns.main(["--type", "srs", "--facts", fp, "--out", out]), 0)
            self.assertEqual(ns.main(["--type", "SRS", "--facts", fp, "--out", out]), 2)
            self.assertEqual(ns.main(["--type", "SRS", "--facts", fp, "--out", out, "--force"]), 0)
            self.assertEqual(ns.main(["--list"]), 0)


if __name__ == "__main__":
    unittest.main()
