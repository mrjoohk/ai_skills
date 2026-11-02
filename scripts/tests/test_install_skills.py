"""Installer integration checks use isolated projects and never modify a real project."""
import hashlib
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("skill_installer", ROOT / "scripts/install_skills.py")
installer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(installer)


class TestInstall(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.project = self.tmp / "project"

    def install(self, *args):
        return installer.main(["--project-root", str(self.project), "--pipeline", "office-documents", *args])

    def legacy(self, name="office-com-reader"):
        entry = self.project / ".claude/skills" / name / "SKILL.md"
        entry.parent.mkdir(parents=True)
        source = ROOT / "archive/document-skills-2026-10-25" / (name + ".SKILL.md")
        entry.write_bytes(source.read_bytes())
        return entry

    def test_catalog_has_unique_merged_entrypoints(self):
        catalog, paths = installer.load_catalog()
        self.assertEqual(len(paths), 38)
        self.assertFalse(set(catalog["skill_aliases"]) & set(paths))
        for name, alias in catalog["skill_aliases"].items():
            self.assertIn(alias["skill"], paths)

    def test_fresh_installs_template_and_tools(self):
        self.assertEqual(self.install(), 0)
        self.assertTrue((self.project / "tools/doc-writer/template_profiles.py").is_file())
        self.assertTrue((self.project / "document_templates/technical-report/template.package.zip").is_file())
        self.assertTrue((self.project / ".claude/skills/doc-writer/backends/hwp/scripts/hwpx_api.py").is_file())
        self.assertTrue((self.project / ".claude/skills/doc-writer/backends/hwp/e2e/hwpx_drm_e2e.py").is_file())
        self.assertTrue((self.project / "tools/hwpx-drm/e2e/hwpx_drm_e2e.py").is_file())
        self.assertFalse((self.project / ".claude/skills/office-com-reader").exists())

    def test_sdd_uml_pipeline_is_self_contained_skills(self):
        self.assertEqual(installer.main(["--project-root", str(self.project), "--pipeline", "sdd-uml"]), 0)
        skill = self.project / ".claude/skills/sdd-uml"
        for rel in ("SKILL.md", "runtime/sdd_uml.py", "backends/plantuml/scripts/plantuml_backend.py",
                    "backends/plantuml/vendor/plantuml-1.2022.12.jar", "templates/sdd-v1/profile.json"):
            self.assertTrue((skill / rel).is_file(), rel)                  # 스킬 하나로 돈다(브리지 워커도 이 사본을 쓴다)
        self.assertFalse((self.project / "tools/sdd-uml").exists())
        self.assertFalse((self.project / "tools/plantuml").exists())
        self.assertTrue((self.project / ".claude/skills/doc-writer/runtime/write_doc.py").is_file())
        self.assertTrue((self.project / ".claude/skills/office-drm-bridge/scripts/bridge_worker.py").is_file())

    def test_icd_pipeline_is_self_contained_skills(self):
        self.assertEqual(installer.main(["--project-root", str(self.project), "--pipeline", "icd"]), 0)
        skills = self.project / ".claude/skills"
        for rel in ("icd-writer/SKILL.md", "icd-writer/references/workflow.md", "icd-writer/runtime/icd_render_check.py",
                    "icd-writer/runtime/icd_spec_sizes.py", "icd-writer/runtime/struct2icd.py",
                    "icd-writer/templates/icd-v1/uml/icd_style.puml", "icd-writer/templates/icd-v1/uml/IFC_CTX.puml",
                    "sdd-uml/runtime/sdd_uml.py", "sdd-uml/backends/plantuml/vendor/plantuml-1.2022.12.jar",
                    "doc-writer/runtime/write_doc.py", "office-drm-bridge/scripts/bridge_worker.py", "office-drm-bridge/insert_pin.json"):
            self.assertTrue((skills / rel).is_file(), rel)                  # 그리기 엔진(sdd-uml)·작성기·브리지가 나란히(워커가 이 사본을 쓴다)
        self.assertFalse((self.project / "tools/icd-writer").exists())
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
        result = subprocess.run([sys.executable, "-B", str(skills / "icd-writer/runtime/icd_render_check.py"), str(self.project / "none"),
                                 "--summary"], cwd=self.project, env=env, capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)   # 형제 sdd-uml 을 찾았다(못 찾으면 3) — 폴더 없음 2

    def test_without_tools_is_self_contained_skill(self):
        self.assertEqual(self.install("--without-project-tools"), 0)
        self.assertTrue((self.project / ".claude/skills/doc-writer/templates/technical-report/profile.json").is_file())
        for rel in ("runtime/write_doc.py", "runtime/fake_write.py", "runtime/insert_doc.py", "runtime/_paths.py"):
            self.assertTrue((self.project / ".claude/skills/doc-writer" / rel).is_file(), rel)   # 스킬만으로 작성기가 돈다
        self.assertTrue((self.project / ".claude/skills/office-drm-bridge/insert_pin.json").is_file())
        self.assertTrue((self.project / ".claude/skills/doc-writer/backends/hwp/e2e/hwpx_drm_e2e.py").is_file())
        self.assertFalse((self.project / "tools").exists())
        self.assertFalse((self.project / "document_templates").exists())

    def test_e2e_driver_runs_without_com_in_both_runtimes_and_tools(self):
        self.assertEqual(self.install("--target", "both"), 0)
        backends = [self.project / home / "skills/doc-writer/backends/hwp" for home in (".claude", ".agents")]
        backends.append(self.project / "tools/hwpx-drm")
        env = dict(os.environ, AI_PROJECT_ROOT=str(self.project), PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
        for backend in backends:
            with self.subTest(backend=backend):
                help_result = subprocess.run([sys.executable, "-X", "utf8", "-B", str(backend / "e2e/hwpx_drm_e2e.py"), "--help"],
                                             cwd=self.project, env=env, capture_output=True, text=True, encoding="utf-8", timeout=30)
                self.assertEqual(help_result.returncode, 0, help_result.stdout + help_result.stderr)
                self.assertIn("--project-root", help_result.stdout)
                result = subprocess.run([sys.executable, "-X", "utf8", "-B", "-m", "unittest", "discover", "-s", str(backend / "tests"),
                                         "-p", "test_e2e_driver.py", "-q"], cwd=self.project, env=env, capture_output=True,
                                        text=True, encoding="utf-8", timeout=60)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse((self.project / "_drmtest").exists())

    def test_conflict_is_checked_before_any_copy(self):
        target = self.project / ".claude/skills/doc-writer/SKILL.md"
        target.parent.mkdir(parents=True)
        target.write_text("local edit", encoding="utf-8")
        self.assertEqual(self.install(), 1)
        self.assertEqual(target.read_text(), "local edit")
        self.assertFalse((self.project / "tools").exists())

    def test_legacy_requires_explicit_migration(self):
        entry = self.legacy()
        with self.assertRaises(SystemExit):
            self.install()
        self.assertTrue(entry.is_file())
        self.assertFalse((self.project / "tools").exists())

    def test_migration_archives_only_known_entrypoint_preserving_extras(self):
        entry = self.legacy()
        extra = entry.parent / "custom.txt"
        extra.write_text("keep")
        self.assertEqual(self.install("--migrate-legacy"), 0)
        archived = list((self.project / ".claude/retired-skills/office-com-reader").glob("SKILL.*.md"))
        self.assertEqual(len(archived), 1)
        self.assertFalse(entry.exists())
        self.assertEqual(extra.read_text(), "keep")
        self.assertEqual(self.install("--migrate-legacy"), 0)

    def test_customized_legacy_blocks_migration_without_writes(self):
        entry = self.legacy()
        entry.write_text(entry.read_text(encoding="utf-8")+"\ncustom", encoding="utf-8")
        before = hashlib.sha256(entry.read_bytes()).digest()
        with self.assertRaises(SystemExit):
            self.install("--migrate-legacy", "--overwrite")
        self.assertEqual(hashlib.sha256(entry.read_bytes()).digest(), before)
        self.assertFalse((self.project / "tools").exists())

    def test_dry_run_never_moves_legacy(self):
        entry = self.legacy()
        self.assertEqual(self.install("--migrate-legacy", "--dry-run"), 0)
        self.assertTrue(entry.exists())
        self.assertFalse((self.project / "tools").exists())

    def test_required_resource_is_checked_before_any_copy(self):
        catalog, paths = installer.load_catalog()
        catalog["project_resources"][0]["required_files"].append("__missing_writer__.py")
        with mock.patch.object(installer, "load_catalog", return_value=(catalog, paths)):
            with self.assertRaises(SystemExit):
                self.install()
        self.assertFalse(self.project.exists())

    def test_codex_target_uses_agents_and_check_is_read_only(self):
        self.assertEqual(self.install("--target", "codex"), 0)
        self.assertTrue((self.project / ".agents/skills/doc-writer/SKILL.md").is_file())
        self.assertFalse((self.project / ".claude").exists())
        self.assertEqual(self.install("--target", "codex", "--check"), 0)
        target = self.project / ".agents/skills/doc-writer/SKILL.md"
        target.unlink()
        self.assertEqual(self.install("--target", "codex", "--check"), 1)
        self.assertFalse(target.exists())

    def test_both_targets_share_project_tools_once(self):
        self.assertEqual(self.install("--target", "both"), 0)
        claude = self.project / ".claude/skills/doc-writer/SKILL.md"
        codex = self.project / ".agents/skills/doc-writer/SKILL.md"
        self.assertEqual(claude.read_bytes(), codex.read_bytes())
        self.assertTrue((self.project / "tools/doc-writer/write_doc.py").is_file())

    def test_conflict_in_codex_prevents_writing_claude(self):
        target = self.project / ".agents/skills/doc-writer/SKILL.md"
        target.parent.mkdir(parents=True)
        target.write_text("local")
        self.assertEqual(self.install("--target", "both"), 1)
        self.assertFalse((self.project / ".claude").exists())
        self.assertFalse((self.project / "tools").exists())

    def test_categories_are_unioned_without_other_pipeline_skills(self):
        result = installer.main(["--project-root", str(self.project), "--category", "agent_orchestration",
                                 "--category", "engineering_pipeline", "--target", "both",
                                 "--without-project-tools"])
        self.assertEqual(result, 0)
        for target in (".claude", ".agents"):
            names = {p.parent.name for p in (self.project / target / "skills").glob("*/SKILL.md")}
            self.assertEqual(len(names), 17)
            self.assertIn("uf-designer", names)
            self.assertIn("agent-executor", names)
            self.assertNotIn("defense-proposal-writer", names)

    def test_codex_migration_archives_in_same_runtime(self):
        entry = self.project / ".agents/skills/office-com-reader/SKILL.md"
        entry.parent.mkdir(parents=True)
        entry.write_bytes((ROOT / "archive/document-skills-2026-10-25/office-com-reader.SKILL.md").read_bytes())
        self.assertEqual(self.install("--target", "codex", "--migrate-legacy"), 0)
        self.assertFalse(entry.exists())
        self.assertEqual(len(list((self.project / ".agents/retired-skills/office-com-reader").glob("SKILL.*.md"))), 1)
        self.assertFalse((self.project / ".claude").exists())

    def shared(self, *args):
        return installer.main(["--scope", "user", "--user-home", str(self.tmp / "home"),
                               "--mode", "link", "--pipeline", "general", "--target", "both", *args])

    def test_user_links_are_real_shared_folders_and_idempotent(self):
        self.assertEqual(self.shared(), 0)
        _, paths = installer.load_catalog()
        for runtime in (".agents", ".claude"):
            entry = self.tmp / "home" / runtime / "skills/project-summarizer"
            self.assertTrue(installer.is_directory_link(entry))
            self.assertEqual(entry.resolve(), paths["project-summarizer"].resolve())
            self.assertEqual((entry / "SKILL.md").read_bytes(), (paths["project-summarizer"] / "SKILL.md").read_bytes())
        self.assertFalse((self.tmp / "home/tools").exists())
        self.assertEqual(self.shared(), 0)
        self.assertEqual(self.shared("--check"), 0)

    def test_user_link_dry_run_and_missing_check_do_not_write(self):
        self.assertEqual(self.shared("--dry-run"), 0)
        self.assertFalse((self.tmp / "home").exists())
        self.assertEqual(self.shared("--check"), 1)
        self.assertFalse((self.tmp / "home").exists())

    def test_existing_copy_blocks_all_links_and_preserves_custom_files(self):
        entry = self.tmp / "home/.agents/skills/project-summarizer"
        entry.mkdir(parents=True)
        (entry / "SKILL.md").write_text("custom skill")
        (entry / "custom.txt").write_text("keep")
        self.assertEqual(self.shared(), 1)
        self.assertEqual((entry / "SKILL.md").read_text(), "custom skill")
        self.assertEqual((entry / "custom.txt").read_text(), "keep")
        self.assertFalse((self.tmp / "home/.claude").exists())

    def test_different_and_dangling_links_are_preserved(self):
        entry = self.tmp / "home/.agents/skills/project-summarizer"
        entry.parent.mkdir(parents=True)
        other = self.tmp / "other"
        other.mkdir()
        installer.create_directory_link(other, entry)
        self.assertEqual(self.shared(), 1)
        self.assertEqual(entry.resolve(), other.resolve())
        # A now-missing target must not be mistaken for an unused name.
        other.rmdir()
        self.assertTrue(os.path.lexists(entry))
        self.assertEqual(self.shared(), 1)
        self.assertFalse((self.tmp / "home/.claude").exists())

    def test_linked_installation_parent_cannot_escape_user_home(self):
        home = self.tmp / "home"
        home.mkdir()
        outside = self.tmp / "outside"
        outside.mkdir()
        installer.create_directory_link(outside, home / ".agents")
        with self.assertRaises(SystemExit):
            self.shared()
        self.assertEqual(list(outside.iterdir()), [])
        self.assertFalse((home / ".claude").exists())

    def test_source_cannot_escape_canonical_library(self):
        catalog, paths = installer.load_catalog()
        outside = self.tmp / "outside"
        outside.mkdir()
        (outside / "SKILL.md").write_text("outside")
        paths["project-summarizer"] = outside
        with mock.patch.object(installer, "load_catalog", return_value=(catalog, paths)):
            with self.assertRaises(SystemExit):
                self.shared()
        self.assertFalse((self.tmp / "home").exists())

    def test_project_links_also_omit_tools(self):
        self.assertEqual(self.install("--mode", "link", "--target", "both"), 0)
        self.assertTrue(installer.is_directory_link(self.project / ".agents/skills/doc-writer"))
        self.assertFalse((self.project / "tools").exists())
        self.assertFalse((self.project / "document_templates").exists())

    def test_user_copy_omits_project_resources(self):
        home = self.tmp / "home"
        self.assertEqual(installer.main(["--scope", "user", "--user-home", str(home),
                                         "--pipeline", "office-documents", "--target", "codex"]), 0)
        self.assertFalse(installer.is_directory_link(home / ".agents/skills/doc-writer"))
        self.assertTrue((home / ".agents/skills/doc-writer/runtime/write_doc.py").is_file())
        self.assertFalse((home / "tools").exists())
        self.assertFalse((home / "document_templates").exists())

    def test_user_scope_uses_home_without_project_argument(self):
        home = self.tmp / "default-home"
        with mock.patch.object(installer.Path, "home", return_value=home):
            self.assertEqual(installer.main(["--scope", "user", "--mode", "link", "--pipeline", "general"]), 0)
        self.assertTrue(installer.is_directory_link(home / ".claude/skills/project-summarizer"))

    def test_link_mode_refuses_replacement_and_legacy_movement_flags(self):
        for flag in ("--overwrite", "--migrate-legacy"):
            with self.subTest(flag=flag), self.assertRaises(SystemExit):
                self.shared(flag)
        self.assertFalse((self.tmp / "home").exists())

    def test_link_mode_preserves_legacy_entrypoints(self):
        entry = self.tmp / "home/.agents/skills/office-com-reader/SKILL.md"
        entry.parent.mkdir(parents=True)
        entry.write_text("custom legacy skill")
        self.assertEqual(installer.main(["--scope", "user", "--user-home", str(self.tmp / "home"),
                                         "--mode", "link", "--pipeline", "office-documents", "--target", "both"]), 1)
        self.assertEqual(entry.read_text(), "custom legacy skill")
        self.assertFalse((self.tmp / "home/.claude").exists())

    def test_link_failure_removes_only_links_created_in_this_run(self):
        create = installer.create_directory_link
        calls = []
        def fail_second(source, target):
            calls.append(target)
            if len(calls) == 2:
                raise OSError("simulated link failure")
            create(source, target)
        with mock.patch.object(installer, "create_directory_link", side_effect=fail_second):
            with self.assertRaises(SystemExit):
                self.shared()
        self.assertEqual(len(calls), 2)
        self.assertFalse(any(os.path.lexists(path) for path in calls))
        self.assertTrue((ROOT / "skills/general/project-summarizer/SKILL.md").is_file())

    @unittest.skipUnless(os.name == "nt", "Windows junction fallback")
    def test_windows_junction_fallback_does_not_need_symlink_privilege(self):
        source = self.tmp / "source with ' quote"
        source.mkdir()
        (source / "SKILL.md").write_text("shared")
        target = self.tmp / "target with ' quote"
        denied = OSError("Symlink privilege not held")
        denied.winerror = 1314
        with mock.patch.object(installer.Path, "symlink_to", side_effect=denied):
            installer.create_directory_link(source, target)
        self.assertTrue(installer.is_directory_link(target))
        self.assertEqual(target.resolve(), source.resolve())
        self.assertEqual((target / "SKILL.md").read_text(), "shared")

    def test_scope_arguments_reject_ambiguous_installation_roots(self):
        for args in (["--scope", "user", "--project-root", str(self.project)],
                     ["--user-home", str(self.tmp / "home"), "--project-root", str(self.project)],
                     []):
            with self.subTest(args=args), self.assertRaises(SystemExit):
                installer.main(["--pipeline", "general", *args])
        self.assertFalse(self.project.exists())


if __name__ == "__main__":
    unittest.main()

