"""Generated starter snapshot ownership and dual-runtime behavior."""
import importlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
builder = importlib.import_module("build_project_template")


class TestTemplateBuild(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        repo = self.tmp / "repo"
        library = repo / "skills"
        self.source = library / "engineering_pipeline/example"
        self.source.mkdir(parents=True)
        (self.source / "SKILL.md").write_text("---\nname: example\ndescription: Example\n---\nBody\n", encoding="utf-8")
        self.project = self.tmp / "project"
        catalog = {"categories": {"engineering_pipeline": ["example"]}, "pipelines": {},
                   "project_template": {"categories": ["engineering_pipeline"], "include_skills": []}}
        (library / "pipelines.json").write_text(json.dumps(catalog), encoding="utf-8")
        self.enterContext(mock.patch.object(builder.installer, "ROOT", repo))
        self.enterContext(mock.patch.object(builder.installer, "LIBRARY", library))

    def run_build(self, *args):
        return builder.main(["--project-root", str(self.project), *args])

    def test_build_check_and_runtime_copies(self):
        self.assertEqual(self.run_build(), 0)
        for target in (".claude", ".agents"):
            self.assertEqual((self.project / target / "skills/example/SKILL.md").read_bytes(),
                             (self.source / "SKILL.md").read_bytes())
        self.assertEqual(self.run_build("--check"), 0)
        (self.project / ".agents/skills/example/SKILL.md").unlink()
        self.assertEqual(self.run_build("--check"), 1)

    def use_shared_mode(self):
        path = builder.installer.LIBRARY / "pipelines.json"
        catalog = json.loads(path.read_text())
        catalog["project_template"]["mode"] = "shared"
        path.write_text(json.dumps(catalog))

    def test_shared_starter_has_no_skill_copies_and_snapshot_is_explicit(self):
        self.use_shared_mode()
        self.assertEqual(self.run_build(), 0)
        manifest = json.loads((self.project / builder.MANIFEST).read_text())
        self.assertEqual(manifest["mode"], "shared")
        self.assertEqual(manifest["files"], [])
        self.assertFalse((self.project / ".agents").exists())
        self.assertEqual(self.run_build("--check"), 0)
        self.assertEqual(self.run_build("--mode", "snapshot"), 0)
        self.assertTrue((self.project / ".agents/skills/example/SKILL.md").is_file())

    def test_shared_migration_prunes_only_verified_snapshot_files(self):
        self.assertEqual(self.run_build(), 0)
        custom = self.project / ".agents/skills/example/custom.md"
        custom.write_text("preserve")
        self.use_shared_mode()
        self.assertEqual(self.run_build(), 2)
        self.assertEqual(self.run_build("--prune"), 0)
        self.assertFalse((self.project / ".agents/skills/example/SKILL.md").exists())
        self.assertEqual(custom.read_text(), "preserve")
        self.assertEqual(self.run_build("--check"), 0)

    def test_shared_migration_preserves_modified_snapshot(self):
        self.assertEqual(self.run_build(), 0)
        custom = self.project / ".agents/skills/example/SKILL.md"
        custom.write_text("user change")
        self.use_shared_mode()
        before = (self.project / builder.MANIFEST).read_bytes()
        self.assertEqual(self.run_build("--prune"), 2)
        self.assertEqual(custom.read_text(), "user change")
        self.assertTrue((self.project / ".claude/skills/example/SKILL.md").is_file())
        self.assertEqual((self.project / builder.MANIFEST).read_bytes(), before)

    def test_source_update_refreshes_only_intact_generated_files(self):
        self.run_build()
        (self.source / "SKILL.md").write_text("new body\n", encoding="utf-8")
        self.assertEqual(self.run_build("--check"), 1)
        self.assertEqual(self.run_build(), 0)
        self.assertEqual((self.project / ".agents/skills/example/SKILL.md").read_text(), "new body\n")

    def test_local_edit_prevents_all_updates(self):
        self.run_build()
        local = self.project / ".agents/skills/example/SKILL.md"
        local.write_text("user edit")
        (self.source / "new.md").write_text("new")
        manifest = self.project / builder.MANIFEST
        before = manifest.read_bytes()
        self.assertEqual(self.run_build(), 2)
        self.assertEqual(local.read_text(), "user edit")
        self.assertFalse((self.project / ".claude/skills/example/new.md").exists())
        self.assertEqual(manifest.read_bytes(), before)

    def test_unmanaged_file_is_not_overwritten_on_first_build(self):
        local = self.project / ".claude/skills/example/SKILL.md"
        local.parent.mkdir(parents=True)
        local.write_text("user-owned")
        self.assertEqual(self.run_build(), 2)
        self.assertEqual(local.read_text(), "user-owned")
        self.assertFalse((self.project / ".agents").exists())

    def test_prune_only_manifest_owned_intact_files(self):
        obsolete = self.source / "old.md"
        obsolete.write_text("generated")
        self.run_build()
        custom = self.project / ".agents/skills/example/custom.md"
        custom.write_text("keep")
        obsolete.unlink()
        self.assertEqual(self.run_build(), 2)
        self.assertEqual(self.run_build("--prune"), 0)
        self.assertFalse((self.project / ".agents/skills/example/old.md").exists())
        self.assertEqual(custom.read_text(), "keep")

    def test_corrupt_manifest_path_cannot_touch_outside_file(self):
        self.run_build()
        victim = self.tmp / "victim.md"
        victim.write_text("keep")
        path = self.project / builder.MANIFEST
        manifest = json.loads(path.read_text())
        manifest["files"][0]["path"] = "../../victim.md"
        path.write_text(json.dumps(manifest))
        self.assertEqual(self.run_build("--prune"), 2)
        self.assertEqual(victim.read_text(), "keep")

    def test_pending_manifest_file_blocks_writes(self):
        self.project.mkdir()
        temporary = self.project / "skills-manifest.json.tmp"
        temporary.write_text("user data")
        self.assertEqual(self.run_build(), 2)
        self.assertFalse((self.project / ".agents").exists())
        self.assertEqual(temporary.read_text(), "user data")

    def test_text_hash_is_stable_across_checkout_line_endings(self):
        self.run_build()
        path = self.project / ".agents/skills/example/SKILL.md"
        path.write_bytes(path.read_text(encoding="utf-8").replace("\n", "\r\n").encode("utf-8"))
        self.assertEqual(self.run_build("--check"), 0)

    def test_noncanonical_manifest_paths_cannot_prune_current_files(self):
        self.run_build()
        path = self.project / builder.MANIFEST
        original = json.loads(path.read_text())
        current = self.project / ".agents/skills/example/SKILL.md"
        before = current.read_bytes()
        (self.source / "new.md").write_text("new", encoding="utf-8")
        for alias in (".agents/skills/example/./SKILL.md", ".agents/skills/example//SKILL.md",
                      ".agents/skills/example/SKILL.md/", ".agents/skills/example\\SKILL.md",
                      ".agents/skills/example/SKILL.md.", ".agents/skills/example/SKILL.md:extra"):
            with self.subTest(alias=alias):
                manifest = json.loads(json.dumps(original))
                manifest["files"][0]["path"] = alias
                path.write_text(json.dumps(manifest), encoding="utf-8")
                manifest_before = path.read_bytes()
                self.assertEqual(self.run_build("--prune"), 2)
                self.assertEqual(current.read_bytes(), before)
                self.assertEqual(path.read_bytes(), manifest_before)
                self.assertFalse((self.project / ".claude/skills/example/new.md").exists())

    @unittest.skipUnless(os.name == "nt", "Windows case-insensitive target identity")
    def test_case_alias_is_current_and_retains_previous_ownership(self):
        self.run_build()
        path = self.project / builder.MANIFEST
        manifest = json.loads(path.read_text())
        manifest["files"][0]["path"] = ".agents/skills/EXAMPLE/skill.MD"
        path.write_text(json.dumps(manifest), encoding="utf-8")
        (self.source / "SKILL.md").write_text("updated source", encoding="utf-8")
        self.assertEqual(self.run_build("--prune"), 0)
        current = self.project / ".agents/skills/example/SKILL.md"
        self.assertEqual(current.read_text(), "updated source")
        self.assertEqual(self.run_build("--check"), 0)

    @unittest.skipUnless(os.name == "nt", "Windows case-insensitive target identity")
    def test_duplicate_physical_manifest_targets_block_all_writes(self):
        self.run_build()
        path = self.project / builder.MANIFEST
        manifest = json.loads(path.read_text())
        alias = dict(manifest["files"][0], path=".agents/skills/EXAMPLE/skill.MD")
        manifest["files"].append(alias)
        path.write_text(json.dumps(manifest), encoding="utf-8")
        (self.source / "new.md").write_text("new", encoding="utf-8")
        self.assertEqual(self.run_build("--prune"), 2)
        self.assertTrue((self.project / ".agents/skills/example/SKILL.md").is_file())
        self.assertFalse((self.project / ".claude/skills/example/new.md").exists())

    def test_malformed_manifest_entries_block_writes_without_traceback(self):
        self.run_build()
        path = self.project / builder.MANIFEST
        original = json.loads(path.read_text())
        entry = original["files"][0]
        (self.source / "new.md").write_text("new", encoding="utf-8")
        malformed = [None, [], 1, "text", {}, dict(entry, path=None), dict(entry, path=42),
                     dict(entry, source=None), dict(entry, source="../../outside"),
                     dict(entry, sha256=None), dict(entry, sha256="not-a-hash")]
        for value in malformed:
            with self.subTest(entry=value):
                manifest = dict(original, files=[value])
                path.write_text(json.dumps(manifest), encoding="utf-8")
                before = path.read_bytes()
                self.assertEqual(self.run_build("--prune"), 2)
                self.assertEqual(path.read_bytes(), before)
                self.assertTrue((self.project / ".agents/skills/example/SKILL.md").is_file())
                self.assertFalse((self.project / ".claude/skills/example/new.md").exists())
        for value in ([], dict(original, files=None), dict(original, schema_version=True)):
            with self.subTest(manifest=value):
                path.write_text(json.dumps(value), encoding="utf-8")
                self.assertEqual(self.run_build(), 2)
                self.assertFalse((self.project / ".claude/skills/example/new.md").exists())

    def test_modified_stale_owned_file_prevents_prune_and_pending_copies(self):
        obsolete = self.source / "old.md"
        obsolete.write_text("generated", encoding="utf-8")
        self.run_build()
        obsolete.unlink()
        edited = self.project / ".agents/skills/example/old.md"
        edited.write_text("local modification", encoding="utf-8")
        (self.source / "new.md").write_text("new", encoding="utf-8")
        path = self.project / builder.MANIFEST
        before = path.read_bytes()
        self.assertEqual(self.run_build("--prune"), 2)
        self.assertEqual(edited.read_text(), "local modification")
        self.assertEqual(path.read_bytes(), before)
        self.assertFalse((self.project / ".claude/skills/example/new.md").exists())

    def test_check_does_not_create_or_refresh_missing_files(self):
        self.assertEqual(self.run_build("--check"), 1)
        self.assertFalse(self.project.exists())
        self.run_build()
        (self.project / ".agents/skills/example/SKILL.md").unlink()
        (self.source / "new.md").write_text("new", encoding="utf-8")
        before = {p.relative_to(self.project): p.read_bytes()
                  for p in self.project.rglob("*") if p.is_file()}
        self.assertEqual(self.run_build("--check"), 1)
        after = {p.relative_to(self.project): p.read_bytes()
                 for p in self.project.rglob("*") if p.is_file()}
        self.assertEqual(after, before)

    def test_source_escape_is_rejected_before_project_creation(self):
        outside = self.tmp / "outside.md"
        outside.write_text("outside canonical library", encoding="utf-8")
        target = self.project / ".agents/skills/example/SKILL.md"
        # A linked canonical skill can yield such a source through build_payload.
        payload = [(outside, target, self.project / ".agents/skills")]
        with mock.patch.object(builder.installer, "build_payload", return_value=payload):
            self.assertEqual(self.run_build(), 2)
        self.assertFalse(self.project.exists())
        self.assertEqual(outside.read_text(), "outside canonical library")


if __name__ == "__main__":
    unittest.main()

