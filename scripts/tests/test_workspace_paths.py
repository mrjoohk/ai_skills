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
        rules = repo / "templates/project/GLOBAL_RULES.md"
        rules.parent.mkdir(parents=True)
        rules.write_text("# GLOBAL_RULES.md\n\nCommon default\n", encoding="utf-8")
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

    def test_workspace_rules_carry_the_defaults_and_keep_local_text(self):
        with mock.patch.object(setup.installer, "ROOT", self.repo):
            fresh = setup.merge_workspace_rules("")
            self.assertTrue(fresh.startswith("# GLOBAL_RULES.md\n"))
            self.assertIn("Common default", fresh)
            # A file from an earlier version: local text on both sides stays, the shared block goes.
            merged = setup.merge_workspace_rules("# Mine\n\nLocal rule\n\n" + setup.merge_guidance("") + "\nAfter it\n")
            self.assertTrue(merged.startswith("# Mine\n\nLocal rule\n"))
            self.assertIn("After it\n", merged)
            self.assertEqual((merged.count("Common default"), merged.count(setup.BEGIN), merged.count(setup.END)), (1, 0, 0))
            with self.assertRaises(ValueError):
                setup.merge_workspace_rules("# Mine\n" + setup.BEGIN)
            self.assertEqual(setup.merge_workspace_rules(merged), merged)
            rules = self.repo / "templates/project/GLOBAL_RULES.md"
            rules.write_text(rules.read_text(encoding="utf-8").replace("Common default", "New default"), encoding="utf-8")
            updated = setup.merge_workspace_rules(merged)
            self.assertEqual(updated, merged.replace("Common default", "New default"))

    def test_real_defaults_stay_short(self):
        """Read in every session: move detail to a skill or docs/guides instead of raising the limit."""
        defaults = setup.common_defaults()
        self.assertIn("## Project folders", defaults)
        self.assertLessEqual(len(defaults.encode("utf-8")), 8 * 1024)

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
            self.assertIn("Common default", (self.root / "GLOBAL_RULES.md").read_text(encoding="utf-8"))
            self.assertNotIn("Common default", global_rules.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
