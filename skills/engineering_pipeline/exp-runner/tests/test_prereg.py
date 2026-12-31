import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import prereg  # noqa: E402


class Prereg(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / "run.py").write_text("v1", encoding="utf-8")
        (self.root / "set.json").write_text("[1]", encoding="utf-8")
        self.file = self.root / "reports" / "p.json"

    def cmd(self, name, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = prereg.main([name, str(self.file), "--project-root", str(self.root), *args])
        return code, out.getvalue()

    def edit(self, **values):
        data = json.loads(self.file.read_text(encoding="utf-8"))
        data.update(values)
        self.file.write_text(json.dumps(data), encoding="utf-8")

    def fixed(self):
        self.cmd("init", "--question", "좋아지는가?")
        self.cmd("add", "--code", "run.py", "--data", "set.json", "--output", "results/a")
        self.edit(design="rd/plan.md", experiments={"systems": ["a", "b"]}, statistics="mean", decision_rule="a<b",
                  cost_estimate="1h", known_limits=["one set"])
        data = json.loads(self.file.read_text(encoding="utf-8"))
        data["data_rules"]["what"] = "test split, not seen"
        self.edit(data_rules=data["data_rules"])
        code, out = self.cmd("fix", "--by", "사용자: \"고정하고 실행\"")
        self.assertEqual(code, 0, out)

    def test_draft_with_gaps_is_not_fixed(self):
        self.cmd("init")
        code, out = self.cmd("fix", "--by", "x")
        self.assertEqual(code, 1)
        for part in ("question", "decision_rule", "outputs", "no code or data hash"):
            self.assertIn(part, out)
        self.assertEqual(self.cmd("check")[0], 1)

    def test_fixed_file_passes_and_cannot_be_reopened(self):
        self.fixed()
        self.assertEqual(self.cmd("check", "--before-run")[0], 0)
        self.assertEqual(self.cmd("fix", "--by", "x")[0], 2)
        self.assertEqual(self.cmd("add", "--code", "run.py")[0], 2)
        self.assertEqual(self.cmd("init")[0], 2)

    def test_changed_rule_is_found(self):
        self.fixed()
        self.edit(decision_rule="a<=b")
        code, out = self.cmd("check")
        self.assertEqual(code, 1)
        self.assertIn("edited after", out)

    def test_changed_code_needs_a_deviation_for_exactly_that_version(self):
        self.fixed()
        (self.root / "run.py").write_text("v2", encoding="utf-8")
        self.assertIn("changed: run.py", self.cmd("check")[1])
        self.assertEqual(self.cmd("deviate", "--path", "run.py", "--why", "crash", "--by", "ok")[0], 0)
        self.assertEqual(self.cmd("check")[0], 0)
        (self.root / "run.py").write_text("v3", encoding="utf-8")
        self.assertEqual(self.cmd("check")[0], 1)

    def test_missing_data_and_existing_output_are_found(self):
        self.fixed()
        (self.root / "results" / "a").mkdir(parents=True)
        self.assertEqual(self.cmd("check", "--before-run")[0], 0)       # an empty folder is not a result
        (self.root / "results" / "a" / "rows.json").write_text("[]", encoding="utf-8")
        self.assertEqual(self.cmd("check")[0], 0)
        self.assertIn("already exists", self.cmd("check", "--before-run")[1])
        (self.root / "set.json").unlink()
        self.assertIn("cannot read set.json", self.cmd("check")[1])

    def test_older_layout_is_read(self):
        digest = prereg.sha256(self.root / "run.py")
        self.file.parent.mkdir()
        old = {"status": "fixed", "code_state": {"files_sha256": {"run.py": digest}},
               "earlier_stages": {"a": {"file": "set.json", "sha256": prereg.sha256(self.root / "set.json")}}}
        self.file.write_text(json.dumps(old), encoding="utf-8")
        code, out = self.cmd("check")
        self.assertEqual(code, 0, out)
        self.assertIn("2 file(s)", out)
        self.assertIn("WARN", out)

    def test_file_without_known_hashes_does_not_pass(self):
        self.file.parent.mkdir()
        self.file.write_text('{"status": "fixed", "code": {"run.py": "abc"}}', encoding="utf-8")
        self.assertIn("nothing was compared", self.cmd("check")[1])
        self.assertEqual(self.cmd("check")[0], 1)


if __name__ == "__main__":
    unittest.main()
