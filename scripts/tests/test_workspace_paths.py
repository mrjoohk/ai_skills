"""Portable library discovery and safe merging of shared setup instructions."""
import importlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
paths = importlib.import_module("workspace_paths")
setup = importlib.import_module("setup_shared_skills")


class TestWorkspacePaths(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.repo = self.library(self.root)
        self.project = self.root / "project"
        self.project.mkdir()
        (self.project / ".git").write_text("gitdir: elsewhere")
        self.nested = self.project / "src"
        self.nested.mkdir()

    def library(self, parent):
        repo = parent / "ai_skills"
        skill = repo / "skills/general/example"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text("example")
        (repo / "skills/pipelines.json").write_text(json.dumps({"categories": {"general": ["example"]}, "pipelines": {}}))
        return repo

    def test_ancestors_and_worktree_git_file(self):
        self.assertEqual(paths.find_library(self.nested, {}), self.repo)
        self.assertEqual(paths.find_project(self.nested), self.project)
        self.assertEqual(paths.find_library(self.repo / "skills", {}), self.repo)

    def test_nested_instructions_do_not_override_git_project_root(self):
        (self.nested / "AGENTS.md").write_text("Scoped instructions")
        self.assertEqual(paths.find_project(self.nested, {}), self.project)

    def test_workspace_instructions_do_not_capture_unmarked_project(self):
        (self.root / "AGENTS.md").write_text("Workspace rules")
        unmarked = self.root / "another-project"
        unmarked.mkdir()
        self.assertEqual(paths.find_project(unmarked, {}), unmarked)

    def test_explicit_project_override(self):
        self.assertEqual(paths.find_project(self.nested, {"AI_PROJECT_ROOT": str(self.root)}), self.root)
        with self.assertRaises(ValueError):
            paths.find_project(self.nested, {"AI_PROJECT_ROOT": "relative"})

    def test_nearest_workspace_and_explicit_override(self):
        second = self.library(self.project)
        self.assertEqual(paths.find_library(self.nested, {}), second)
        self.assertEqual(paths.find_library(self.nested, {"AI_SKILLS_HOME": str(self.repo)}), self.repo)

    def test_invalid_override_never_silently_falls_back(self):
        for value in ("relative/ai_skills", str(self.root / "missing")):
            with self.subTest(value=value), self.assertRaises(ValueError):
                paths.find_library(self.nested, {"AI_SKILLS_HOME": value})

    def test_catalog_lookup_and_unknown_skill(self):
        self.assertEqual(paths.skill_path(self.repo, "example"), self.repo / "skills/general/example")
        with self.assertRaises(ValueError):
            paths.skill_path(self.repo, "../unknown")

    def test_guidance_preserves_user_text_and_is_idempotent(self):
        original = "# My rules\nKeep my conventions.\n"
        merged = setup.merge_guidance(original)
        self.assertTrue(merged.startswith(original))
        self.assertEqual(setup.merge_guidance(merged), merged)
        customized = merged.replace(setup.GUIDANCE, "Old generated guidance\n")
        self.assertEqual(setup.merge_guidance(customized), merged)
        with self.assertRaises(ValueError):
            setup.merge_guidance(setup.BEGIN)

    def test_setup_dry_run_and_failed_preflight_write_nothing(self):
        home = self.root / "home"
        with mock.patch.object(setup.installer, "ROOT", self.repo), mock.patch.object(setup.installer, "main", return_value=0) as install:
            self.assertEqual(setup.main(["--workspace-root", str(self.root), "--user-home", str(home), "--dry-run"]), 0)
            self.assertEqual(install.call_count, 1)
            self.assertFalse(home.exists())
            self.assertFalse((self.root / "GLOBAL_RULES.md").exists())
        with mock.patch.object(setup.installer, "ROOT", self.repo), mock.patch.object(setup.installer, "main", return_value=1):
            self.assertEqual(setup.main(["--workspace-root", str(self.root), "--user-home", str(home)]), 1)
            self.assertFalse(home.exists())

    def test_actual_setup_links_preserves_guidance_and_checks_idempotently(self):
        home = self.root / "home"
        codex = self.root / "custom-codex-profile"
        codex.mkdir()
        global_rules = codex / "AGENTS.md"
        global_rules.write_text("# Existing personal rules\nKeep this.\n", encoding="utf-8")
        argv = ["--workspace-root", str(self.root), "--user-home", str(home), "--codex-home", str(codex)]
        with mock.patch.object(setup.installer, "ROOT", self.repo), mock.patch.object(setup.installer, "LIBRARY", self.repo / "skills"):
            self.assertEqual(setup.main(argv), 0)
            before = global_rules.read_bytes()
            self.assertEqual(setup.main(argv), 0)
            self.assertEqual(setup.main([*argv, "--check"]), 0)
            self.assertEqual(before, global_rules.read_bytes())
            self.assertTrue(global_rules.read_text().startswith("# Existing personal rules\nKeep this.\n"))
            self.assertEqual((home / ".agents/skills/example").resolve(), self.repo / "skills/general/example")
            self.assertFalse((home / ".codex/AGENTS.md").exists())


if __name__ == "__main__":
    unittest.main()
