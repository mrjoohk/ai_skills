"""New project scaffold: the folders agents are told about exist, and nothing is overwritten."""
import contextlib
import importlib
import io
from pathlib import Path
import re
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
new_project = importlib.import_module("new_project")


class NewProjectTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve() / "demo"

    def run_main(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = new_project.main(["--project-root", str(self.root), *args])
        return code, out.getvalue()

    def test_dry_run_writes_nothing(self):
        self.assertEqual(self.run_main("--dry-run")[0], 0)
        self.assertFalse(self.root.exists())

    def test_default_project(self):
        self.assertEqual(self.run_main("--name", "데모")[0], 0)
        self.assertTrue((self.root / "PROJECT_RULES.md").read_text(encoding="utf-8").startswith("# PROJECT_RULES.md — 데모"))
        self.assertIn("데모", (self.root / "rd/HANDOFF.md").read_text(encoding="utf-8"))
        self.assertIn("data/", (self.root / ".gitignore").read_text(encoding="utf-8"))
        for name in ("graph", "logs", "tools", "policies", "GLOBAL_RULES.md", "README.md", "skills-manifest.json"):
            self.assertFalse((self.root / name).exists(), name)

    def test_folders_match_the_table_agents_read(self):
        """Every folder in the GLOBAL_RULES table is created, or is one that is made only when needed."""
        self.run_main()
        rules = (new_project.TEMPLATE / "GLOBAL_RULES.md").read_text(encoding="utf-8")
        table = rules.split("## Project folders", 1)[1].split("\n- ", 1)[0]
        cells = [line.split("|")[1] for line in table.splitlines() if line.startswith("| `")]
        listed = {name.replace("<id>/", "") for cell in cells for name in re.findall(r"`([^`]+)`", cell)}
        missing = {name for name in listed if not (self.root / name).exists()}
        self.assertEqual(missing, {"output_docs/", "data/", "output/"})
        made = {p.parent.relative_to(self.root).as_posix() + "/" for p in self.root.rglob(".gitkeep")}
        self.assertLessEqual(made, listed)

    def test_nonempty_folder_needs_merge_and_files_survive(self):
        (self.root / "src").mkdir(parents=True)
        (self.root / "src/app.py").write_text("x")
        (self.root / "AGENTS.md").write_text("mine")
        self.assertEqual(self.run_main()[0], 2)
        self.assertFalse((self.root / "CLAUDE.md").exists())
        code, out = self.run_main("--merge", "--tracked", "--standalone")
        self.assertEqual(code, 0)
        self.assertIn("KEEP   AGENTS.md", out)
        self.assertEqual((self.root / "AGENTS.md").read_text(), "mine")
        self.assertFalse((self.root / "src/.gitkeep").exists())
        for name in ("CLAUDE.md", "GLOBAL_RULES.md", "policies/TRACEABILITY.md", "tools/graph_checks.py"):
            self.assertTrue((self.root / name).is_file(), name)
        self.assertIn("Created 0", self.run_main("--merge", "--tracked", "--standalone")[1])

    def test_library_itself_is_refused(self):
        self.root = new_project.TEMPLATE / "x"
        self.assertEqual(self.run_main()[0], 2)
        self.assertFalse(self.root.exists())


if __name__ == "__main__":
    unittest.main()
