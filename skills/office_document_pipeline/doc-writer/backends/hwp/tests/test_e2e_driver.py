"""번들 E2E 드라이버의 경로·판정 보조 함수 시험. COM·실측은 실행하지 않는다."""
import contextlib
import importlib.util
import io
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
import hwp_session  # noqa: E402,F401  (드라이버가 import 하는 모듈을 먼저 올려 둔다)

DRIVER = HERE.parent / "e2e" / "hwpx_drm_e2e.py"


def load_driver():
    if not DRIVER.is_file():
        raise FileNotFoundError("필수 E2E 드라이버 없음: %s" % DRIVER)
    spec = importlib.util.spec_from_file_location("hwpx_drm_e2e_under_test", DRIVER)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestSnapshot(unittest.TestCase):                     # F-082
    def setUp(self):
        self.e = load_driver()
        self.tmp = Path(tempfile.mkdtemp())
        self.orig = (self.e.ROOT, self.e.TPL, self.e.SKILL, self.e.HERE)
        self.e.ROOT = self.tmp
        self.e.TPL = self.tmp / "reference" / "template_backup"
        self.e.SKILL = self.tmp / "tools" / "hwpx-drm"
        self.e.HERE = self.tmp / "tools" / "test_hwpx"
        for d in (self.e.TPL, self.e.SKILL, self.e.HERE, self.tmp / "logs"):
            d.mkdir(parents=True)

    def tearDown(self):
        self.e.ROOT, self.e.TPL, self.e.SKILL, self.e.HERE = self.orig
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_other_workstream_files_ignored(self):
        before = self.e.snapshot()
        (self.tmp / "logs" / "P-099_other.md").write_text("x")       # 다른 세션의 기록
        self.assertEqual(self.e.snapshot() - before, set())

    def test_files_next_to_source_or_root_detected(self):         # 음성대조: 스킬이 만들면 잡힌다
        before = self.e.snapshot()
        (self.e.TPL / "SDP.inspect.md").write_text("x")
        (self.tmp / "hwpx_md.md").write_text("x")
        (self.e.SKILL / "scripts").mkdir()
        (self.e.SKILL / "scripts" / "leak.md").write_text("x")
        self.assertEqual({p.name for p in self.e.snapshot() - before}, {"SDP.inspect.md", "hwpx_md.md", "leak.md"})

    def test_shared_code_path_can_be_reported_outside_project(self):
        outside = self.tmp.parent / "shared-backend" / "leak.md"
        self.assertEqual(self.e.display_path(outside), str(outside))
        self.assertEqual(self.e.display_path(self.tmp / "out.md"), "out.md")


class TestPortableDriver(unittest.TestCase):
    def setUp(self):
        self.e = load_driver()
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.a, self.b = self.base / "a", self.base / "b"
        for p in (self.a, self.b):
            p.mkdir()
        self.enterContext(mock.patch.dict(os.environ, {"AI_PROJECT_ROOT": "", "HWP_EXE": ""}))

    def test_git_root_precedes_nested_guidance_and_explicit_root_precedes_env(self):
        (self.a / ".git").write_text("gitdir: somewhere")
        nested = self.a / "src"
        nested.mkdir()
        (nested / "AGENTS.md").write_text("Scoped guidance")
        self.assertEqual(self.e.project_root(start=nested), self.a)
        with mock.patch.dict(os.environ, {"AI_PROJECT_ROOT": str(self.a)}):
            self.assertEqual(self.e.project_root(start=self.b), self.a)
            self.assertEqual(self.e.project_root(self.b, start=nested), self.b)

    def test_workspace_guidance_does_not_capture_project(self):
        (self.base / "ai_skills/skills").mkdir(parents=True)
        (self.base / "ai_skills/skills/pipelines.json").write_text("{}")
        (self.base / "AGENTS.md").write_text("Workspace rules")
        self.assertEqual(self.e.project_root(start=self.a), self.a)

    def test_same_backend_separates_two_project_commands_and_outputs(self):
        calls = []
        def run(cmd, **kwargs):
            calls.append((cmd, kwargs))
            return mock.Mock(returncode=0, stdout="{}\n", stderr="")
        with mock.patch.object(self.e, "hwp_executable", return_value=None), mock.patch.object(self.e.subprocess, "run", side_effect=run):
            for project in (self.a, self.b):
                self.e.configure_project(project)
                self.assertEqual(self.e.WORK, project / "_drmtest/e2e")
                self.assertEqual(self.e.TPL, project / "reference/template_backup")
                self.e.cli("check", "verify", project / "reference/test.hwpx")
        for (cmd, kwargs), project in zip(calls, (self.a, self.b)):
            self.assertEqual(Path(cmd[1]), HERE.parent / "scripts/hwpx_drm.py")
            self.assertEqual(kwargs["cwd"], str(project))
            self.assertEqual(kwargs["env"]["AI_PROJECT_ROOT"], str(project))
            self.assertEqual(Path(cmd[-1]), project / "_drmtest/e2e/check.log.md")
        self.assertFalse((self.a / "_drmtest").exists())
        self.assertFalse((self.b / "_drmtest").exists())

    def test_help_never_checks_or_starts_hwp(self):
        with mock.patch.object(self.e, "configure_project") as configure, mock.patch.object(self.e.hs, "hwp_pids") as pids, \
                mock.patch.object(self.e.subprocess, "run") as run, contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit) as result:
                self.e.main(["--help"])
        self.assertEqual(result.exception.code, 0)
        configure.assert_not_called()
        pids.assert_not_called()
        run.assert_not_called()

    def test_stale_env_allows_import_help_and_explicit_project_override(self):
        with mock.patch.dict(os.environ, {"AI_PROJECT_ROOT": str(self.base / "missing-project")}):
            driver = load_driver()
            with mock.patch.object(driver.hs, "hwp_pids") as pids, contextlib.redirect_stdout(io.StringIO()):
                with self.assertRaises(SystemExit) as result:
                    driver.main(["--help"])
            self.assertEqual(result.exception.code, 0)
            pids.assert_not_called()
            with mock.patch.object(driver.hs, "hwp_pids", return_value={123}), \
                    mock.patch.object(driver, "hwp_executable", return_value=None), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(driver.main(["--project-root", str(self.a)]), 99)
            self.assertEqual(driver.ROOT, self.a)
            self.assertEqual(driver.WORK, self.a / "_drmtest/e2e")
            self.assertFalse(driver.WORK.exists())

    def test_hwp_executable_override_and_install_detection(self):
        explicit = self.base / "my Hwp.exe"
        explicit.write_bytes(b"not executed")
        self.assertEqual(self.e.hwp_executable(explicit), str(explicit))
        with mock.patch.dict(os.environ, {"HWP_EXE": str(explicit)}):
            self.assertEqual(self.e.hwp_executable(), str(explicit))
        installed = self.base / "Hnc/Office 2024/HOffice130/Bin/Hwp.exe"
        installed.parent.mkdir(parents=True)
        installed.write_bytes(b"not executed")
        with mock.patch.dict(os.environ, {"ProgramFiles(x86)": str(self.base), "ProgramFiles": ""}), mock.patch.object(self.e.shutil, "which", return_value=None):
            self.assertEqual(self.e.hwp_executable(), str(installed))
        with self.assertRaises(ValueError):
            self.e.hwp_executable(self.base / "missing.exe")

    def test_tools_install_uses_sibling_backend(self):
        backend = self.a / "tools/hwpx-drm"
        driver = backend / "e2e/hwpx_drm_e2e.py"
        driver.parent.mkdir(parents=True)
        shutil.copy2(DRIVER, driver)
        spec = importlib.util.spec_from_file_location("installed_hwpx_e2e_under_test", driver)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertEqual(module.SKILL, backend)
        self.assertEqual(module.CLI, backend / "scripts/hwpx_drm.py")
        self.assertFalse((self.a / "_drmtest").exists())


if __name__ == "__main__":
    unittest.main()
