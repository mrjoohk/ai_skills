"""plantuml backend 단위 시험 — 라이브러리: python -m unittest discover -s skills/office_document_pipeline/sdd-uml/backends/plantuml/tests
프로젝트 설치: python -m unittest discover -s tools/plantuml/tests
겹침 판정(규칙 L)은 합성 SVG 로, 환경(doctor·그리기)은 java·jar 가 있을 때만."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
import plantuml_backend as pb  # noqa: E402


def have_java():
    if not pb.jar_path().exists():
        return False
    try:
        return subprocess.run([pb.java_exe(), "-version"], capture_output=True).returncode == 0
    except FileNotFoundError:
        return False


def svg(body, w=400, h=400):
    return '<?xml version="1.0"?><svg xmlns="http://www.w3.org/2000/svg" width="%dpx" height="%dpx"><g>%s</g></svg>' % (w, h, body)


class TestOverlap(unittest.TestCase):
    """겹침 판정 양성·음성 대조(규칙 L) — 합성 SVG."""

    def write(self, text):
        td = tempfile.mkdtemp()
        p = Path(td) / "x.svg"
        p.write_text(text, encoding="utf-8")
        self.addCleanup(shutil.rmtree, td)
        return p

    CLS = ('<g id="elem_A"><rect x="10" y="10" width="80" height="40"/></g>'
           '<g id="elem_B"><rect x="10" y="300" width="80" height="40"/></g>'
           '<g id="elem_C"><rect x="10" y="150" width="80" height="40"/></g>')

    def test_class_line_through_box(self):
        p = self.write(svg(self.CLS + '<g id="link_A_B"><path id="A-to-B" d="M50,50 C50,100 50,250 50,300"/></g>'))
        hits = pb.overlaps(p, "CLS")
        self.assertEqual([(h["rule"], h["shape"]) for h in hits], [("L-1", "C")])

    def test_class_line_around_box(self):
        p = self.write(svg(self.CLS + '<g id="link_A_B"><path id="A-to-B" d="M90,30 L150,30 L150,320 L90,320"/></g>'))
        self.assertEqual(pb.overlaps(p, "CLS"), [])

    def test_class_line_touching_own_ends(self):
        p = self.write(svg(self.CLS + '<g id="link_A_C"><path id="A-to-C" d="M50,50 L50,150"/></g>'))
        self.assertEqual(pb.overlaps(p, "CLS"), [])

    def test_class_shared_segment(self):
        p = self.write(svg(self.CLS + '<g id="link_A_B"><path id="A-to-B" d="M90,30 L150,30 L150,320 L90,320"/></g>'
                                      '<g id="link_C_B"><path id="C-to-B" d="M90,170 L150,170 L150,330 L90,330"/></g>'))
        self.assertIn("L-2", [h["rule"] for h in pb.overlaps(p, "CLS")])

    def test_act_line_through_action_and_decision(self):
        body = ('<rect fill="#F1F1F1" x="100" y="100" width="100" height="40" style="stroke:#181818"/>'
                '<polygon fill="#F1F1F1" points="150,200,175,225,150,250,125,225,150,200" style="stroke:#181818"/>'
                '<line x1="150" y1="20" x2="150" y2="380" style="stroke:#000000;stroke-width:2"/>')
        hits = pb.overlaps(self.write(svg(body)), "ACT")
        self.assertEqual(len([h for h in hits if h["rule"] == "L-1"]), 2)

    def test_act_lane_line_ignored(self):
        body = ('<rect fill="#F1F1F1" x="100" y="100" width="100" height="40" style="stroke:#181818"/>'
                '<line x1="150" y1="0" x2="150" y2="400" style="stroke:#000000;stroke-width:3"/>'
                '<line x1="20" y1="20" x2="20" y2="60" style="stroke:#000000;stroke-width:2"/>')
        self.assertEqual(pb.overlaps(self.write(svg(body)), "ACT"), [])

    def test_act_arrow_into_box_ok(self):
        body = ('<rect fill="#F1F1F1" x="100" y="100" width="100" height="40" style="stroke:#181818"/>'
                '<line x1="150" y1="20" x2="150" y2="100" style="stroke:#000000"/>'
                '<polygon fill="#000000" points="142,80,150,100,158,80,150,88"/>')
        self.assertEqual(pb.overlaps(self.write(svg(body)), "ACT"), [])


class TestReviewOverlap(TestOverlap):
    def test_curve_coincident_runs(self):
        body = self.CLS + ('<g id="link_A_B"><path id="A-to-B" d="M95,30 C95,30 150,30 150,30 C150,30 150,150 150,250 C150,250 95,320 95,320"/></g>'
                           '<g id="link_C_B"><path id="C-to-B" d="M95,170 C95,170 150,170 150,170 C150,170 150,220 150,280 C150,280 95,330 95,330"/></g>')
        hits = pb.overlaps(self.write(svg(body)), "CLS")
        l2 = [h for h in hits if h["rule"] == "L-2"]
        self.assertTrue(l2 and 75 <= l2[0]["points"] <= 85, hits)       # 겹친 길 y 170~250 = 80

    def test_diagonal_shared(self):
        body = self.CLS + ('<g id="link_A_B"><path id="A-to-B" d="M95,40 L300,240"/></g>'
                           '<g id="link_C_B"><path id="C-to-B" d="M150,95 L280,220"/></g>')
        self.assertIn("L-2", [h["rule"] for h in pb.overlaps(self.write(svg(body)), "CLS")])

    def test_bidirectional_link_id(self):
        body = self.CLS + '<g id="link_A_B"><path id="A-B" d="M50,50 C50,100 50,250 50,300"/></g>'
        self.assertIn("L-1", [h["rule"] for h in pb.overlaps(self.write(svg(body)), "CLS")])


@unittest.skipUnless(have_java(), "java 또는 PlantUML jar 없음")
class TestEnv(unittest.TestCase):
    def setUp(self):
        os.environ.setdefault("SDD_UML_FONT", "Noto Sans CJK KR" if not sys.platform.startswith("win") else "Malgun Gothic")

    def test_doctor_bad_dot(self):
        old = os.environ.get("GRAPHVIZ_DOT")
        os.environ["GRAPHVIZ_DOT"] = "/nonexistent/dot"
        try:
            rep = {}
            pb.doctor(rep)
            self.assertTrue(any("dot" in p for p in rep["doctor"]), rep)
        finally:
            if old is None:
                os.environ.pop("GRAPHVIZ_DOT")
            else:
                os.environ["GRAPHVIZ_DOT"] = old

    def test_jar_pinned(self):
        jar, h = pb.check_jar()
        self.assertEqual(h, pb.JAR_SHA256)

    def test_render_ok_and_syntax_error(self):
        td = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, td)
        ok = td / "OK.puml"
        ok.write_text("@startuml\nclass A\nclass B\nA --> B\n@enduml\n", encoding="utf-8")
        bad = td / "BAD.puml"
        bad.write_text("@startuml\nA -> B : x\nend\n@enduml\n", encoding="utf-8")
        res = pb.render_files([ok, bad], td / "out")
        self.assertIsNone(res["OK"], res)
        self.assertTrue((td / "out" / "OK.png").exists() and (td / "out" / "OK.svg").exists())
        self.assertTrue(res["BAD"])
        self.assertFalse((td / "out" / "BAD.png").exists())
        self.assertEqual(pb.overlaps(td / "out" / "OK.svg", "CLS"), [])



class TestPreprocessGate(unittest.TestCase):
    """P-099 — 그리기 전 차단: PlantUML 이 파일·환경 변수·네트워크를 읽어 그림에 실을 수 있는 꼴은 그리지 않는다(java 없이)."""
    BASE = "@startuml X\n!include sdd_style.puml\nA -> B : hi\\nthere\n@enduml\n"

    def test_clean_and_style_include(self):
        self.assertEqual(pb.unsafe_text(self.BASE), [])
        td = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, td)
        self.assertTrue(pb.unsafe_text(self.BASE, td))                       # 작업 폴더에 스타일이 없으면 !include 도 막는다
        (td / "sdd_style.puml").write_text("skinparam dpi 200\n", encoding="utf-8")
        self.assertEqual(pb.unsafe_text(self.BASE, td), [])

    def test_blocked_forms(self):
        cases = {
            "func": self.BASE.replace("hi", '%getenv("FLPW")'),
            "split_func": self.BASE.replace("A -> B : hi\\nthere", 'note over A: %get\\\nenv("FLPW")'),
            "var": self.BASE.replace("A -> B", "!$x = 1\nA -> B"),
            "second_include": self.BASE.replace("A -> B", "!include other_style.puml\nA -> B"),
            "include_path": self.BASE.replace("!include sdd_style.puml", "!include C:/secret_style.puml"),
            "img": self.BASE.replace("hi", "<img:C:/x.png>"),
            "hidden": self.BASE.replace("hi", "h\u200bi"),
            "comment_func": self.BASE.replace("A -> B", "' %getenv(\"X\")\nA -> B"),
        }
        for name, text in cases.items():
            with self.subTest(name=name):
                self.assertTrue(pb.unsafe_text(text), name)

    def test_render_one_refuses_before_java(self):
        from unittest import mock
        td = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, td)
        (td / "sdd_style.puml").write_text("skinparam dpi 200\n", encoding="utf-8")
        with mock.patch.object(pb, "run_jar") as rj:
            png, svg, err = pb.render_one("X", self.BASE.replace("hi", '%getenv("FLPW")'), td, Path("none.jar"))
        self.assertIsNone(png)
        self.assertIn("그리지 않는다", err)
        rj.assert_not_called()
        self.assertFalse((td / "X.puml").exists())                          # 원본도 쓰지 않았다


if __name__ == "__main__":
    unittest.main()
