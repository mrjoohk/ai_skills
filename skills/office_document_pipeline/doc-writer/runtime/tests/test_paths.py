"""스킬 안 배치(.claude/skills/doc-writer/runtime) — 프로젝트 루트·한/글 backend 를 tools/ 없이 찾는다."""
import contextlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
RUNTIME = HERE.parent
sys.path.insert(0, str(RUNTIME))
import _paths                     # noqa: E402
import write_doc as wd            # noqa: E402


class TestProjectRoot(unittest.TestCase):
    def test_layouts(self):
        p = Path(tempfile.gettempdir()) / "proj"
        for home in (".claude", ".agents", ".codex"):
            self.assertEqual(_paths.project_root(p / home / "skills" / "doc-writer" / "runtime"), p.resolve())
        self.assertEqual(_paths.project_root(p / "tools" / "doc-writer"), p.resolve())
        lib = p / "skills" / "office_document_pipeline" / "doc-writer" / "runtime"
        self.assertEqual(_paths.project_root(lib, start=p), p.resolve())

    def test_shared_source_uses_each_project_and_explicit_override(self):
        with tempfile.TemporaryDirectory() as td:
            a, b = Path(td) / "a", Path(td) / "b"
            for project in (a, b):
                (project / ".git").mkdir(parents=True)
                nested = project / "output_docs" / "nested"
                nested.mkdir(parents=True)
                (nested / "AGENTS.md").write_text("scoped rules", encoding="utf-8")
                self.assertEqual(_paths.project_root(RUNTIME, start=nested), project.resolve())
            with mock.patch.dict(os.environ, {"AI_PROJECT_ROOT": str(a)}):
                self.assertEqual(_paths.project_root(RUNTIME, start=b), a.resolve())
                self.assertEqual(_paths.project_root(RUNTIME, explicit=b, start=a), b.resolve())

    def test_workspace_guidance_is_not_a_project_root(self):
        with tempfile.TemporaryDirectory() as td:
            workspace = Path(td)
            (workspace / "ai_skills/skills").mkdir(parents=True)
            (workspace / "ai_skills/skills/pipelines.json").write_text("{}")
            (workspace / "AGENTS.md").write_text("workspace rules")
            project = workspace / "project"
            project.mkdir()
            self.assertEqual(_paths.project_root(RUNTIME, start=project), project)

    def test_shared_runtime_fake_write_keeps_two_projects_separate(self):
        with tempfile.TemporaryDirectory() as td:
            for name in ("a", "b"):
                project = Path(td) / name
                (project / "output_docs").mkdir(parents=True)
                (project / ".git").mkdir()
                template = project / "document_templates" / "technical-report"
                template.mkdir(parents=True)
                shutil.copy(RUNTIME.parent / "templates" / "technical-report" / "template.package.zip", template)
                (project / "output_docs" / "min_spec.md").write_bytes((RUNTIME / "samples" / "minimal_spec.md").read_bytes())
                env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
                env.pop("AI_PROJECT_ROOT", None)
                result = subprocess.run([sys.executable, "-B", str(RUNTIME / "fake_write.py"),
                                         "output_docs/min_spec.md", "output_docs/result.json"],
                                        cwd=project, env=env, capture_output=True, text=True, timeout=120)
                self.assertEqual(result.returncode, 0, (result.stdout + result.stderr)[-2000:])
                import json
                self.assertTrue(json.loads((project / "output_docs/result.json").read_text(encoding="utf-8"))["all_ok"])


class TestInstalledInSkill(unittest.TestCase):
    """설치된 스킬로 돌 때: ROOT = 프로젝트, 한/글 backend = 스킬 안 backends/hwp (프로젝트 tools/hwpx-drm 의 옛 사본이 아니라)."""
    def setUp(self):
        self.proj = Path(tempfile.mkdtemp(prefix="dw_proj_"))
        self.addCleanup(shutil.rmtree, self.proj, True)
        skill = self.proj / ".claude" / "skills" / "doc-writer"
        ignore = shutil.ignore_patterns("__pycache__", "tests")
        shutil.copytree(RUNTIME, skill / "runtime", ignore=ignore)
        shutil.copytree(RUNTIME.parent / "backends" / "hwp", skill / "backends" / "hwp", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(RUNTIME.parent / "templates", skill / "templates", ignore=shutil.ignore_patterns("__pycache__"))
        for d in ("scripts", "tests"):                    # 옛 tools 사본 — 가져오면 실패하게
            old = self.proj / "tools" / "hwpx-drm" / d
            old.mkdir(parents=True)
            for n in ("hwp_session.py", "hwpx_api.py", "fake_hwp.py"):
                (old / n).write_text("raise ImportError('tools copy imported')\n", encoding="utf-8")
        self.runtime = skill / "runtime"

    def run_py(self, code):
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
        r = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, %r)\n%s" % (str(self.runtime), code)],
                           capture_output=True, text=True, env=env, cwd=str(self.proj), timeout=120)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r.stdout.strip().splitlines()

    def test_root_and_backend(self):
        out = self.run_py("import write_doc as w, table_style as t, insert_doc as i, fake_write as f\n"
                          "print(w.ROOT); print(w.hs.__file__); print(f.FakeHwp.__module__, sys.modules['fake_hwp'].__file__)\n"
                          "print(w.profiles.load_profile(None, w.ROOT)['_path'])")
        self.assertEqual(Path(out[0]), self.proj.resolve())
        self.assertIn(os.path.join("doc-writer", "backends", "hwp", "scripts"), out[1])
        self.assertIn(os.path.join("doc-writer", "backends", "hwp", "tests"), out[2])
        self.assertIn(os.path.join("doc-writer", "templates", "technical-report"), out[3])

    def test_fake_write_minimal_spec(self):
        """스킬만 있는 프로젝트에서 가짜 쓰기가 끝까지 돈다(서식은 스킬 templates 의 technical-report)."""
        spec = self.proj / "output_docs" / "min_spec.md"
        spec.parent.mkdir(parents=True)
        text = (RUNTIME / "samples" / "minimal_spec.md").read_text(encoding="utf-8").replace(
            "document_templates/technical-report/template.package.zip",
            ".claude/skills/doc-writer/templates/technical-report/template.package.zip")
        spec.write_text(text, encoding="utf-8")
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
        r = subprocess.run([sys.executable, str(self.runtime / "fake_write.py"), "output_docs/min_spec.md", "output_docs/min.json"],
                           capture_output=True, text=True, env=env, cwd=str(self.proj), timeout=300)
        import json
        res = json.loads((self.proj / "output_docs" / "min.json").read_text(encoding="utf-8"))
        self.assertEqual(r.returncode, 0, (r.stdout + r.stderr)[-2000:] + json.dumps(res, ensure_ascii=False)[:2000])
        self.assertTrue(res["all_ok"])


    def test_fake_write_picks_project_profile_by_template_hash(self):
        """명세에 profile 이 없고 템플릿(보호본 등 모형이 없는 파일)의 해시가 프로젝트 프로파일과 같으면 그 모형으로 흉내 낸다."""
        import hashlib
        import json
        tpl = self.proj / "output_docs" / "templates" / "t.hwpx"
        tpl.parent.mkdir(parents=True)
        tpl.write_bytes(b"BMS DocuRay\x03\x01 project template")
        src = self.runtime.parent / "templates" / "technical-report"
        prof_dir = self.proj / "document_templates" / "proj-common"
        prof_dir.mkdir(parents=True)
        (prof_dir / "model.hwpml").write_bytes((src / "model.hwpml").read_bytes())
        data = json.loads((src / "profile.json").read_text(encoding="utf-8"))
        data.update(id="proj-common", template_sha256=hashlib.sha256(tpl.read_bytes()).hexdigest())
        (prof_dir / "profile.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        (self.proj / "document_templates" / "other").mkdir()
        (self.proj / "document_templates" / "other" / "profile.json").write_text('{"extends": "x"}', encoding="utf-8")
        spec = self.proj / "output_docs" / "s.md"
        spec.write_text((RUNTIME / "samples" / "minimal_spec.md").read_text(encoding="utf-8")
                        .replace("document_templates/technical-report/template.package.zip", "output_docs/templates/t.hwpx")
                        .replace('  "profile": "technical-report",\n', ""), encoding="utf-8")
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")

        def run():
            subprocess.run([sys.executable, str(self.runtime / "fake_write.py"), "output_docs/s.md", "output_docs/r.json"],
                           capture_output=True, text=True, env=env, cwd=str(self.proj), timeout=300)
            return json.loads((self.proj / "output_docs" / "r.json").read_text(encoding="utf-8"))
        res = run()
        self.assertEqual(res.get("profile_auto"), "proj-common", res)
        self.assertFalse(res["checks"]["spec"]["template_modeled"])          # 보호본이라 모형 대조는 못 한다
        self.assertTrue(all(v for g, c in res["checks"].items() if g != "spec" for v in c.values()), res["checks"])
        tpl.write_bytes(b"BMS DocuRay\x03\x01 changed")                    # 음성 대조: 해시가 다르면 고르지 않는다
        self.assertNotIn("profile_auto", run())


class TestProtectionFlag(unittest.TestCase):
    """--protection required 는 명세 머리보다 엄격한 쪽으로만 바꾼다(브리지 write 가 보호 원본·요청을 넘긴다)."""
    def run_main(self, *flags):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        spec = tmp / "s.md"
        spec.write_text((RUNTIME / "samples" / "minimal_spec.md").read_text(encoding="utf-8"), encoding="utf-8")
        seen = {}

        def fake_write(s, meta, blocks, **kw):
            seen.update(meta)
            return {"ok": False, "error": "시험", "plan": {}, "warnings": [], "needs": []}

        @contextlib.contextmanager
        def session(**kw):
            yield object()
        with mock.patch.object(wd, "ROOT", tmp), mock.patch.object(wd, "write", fake_write), \
                mock.patch.object(wd.api, "HwpxSession", session), contextlib.redirect_stdout(io.StringIO()):
            wd.main([str(spec)] + list(flags))
        return seen.get("protection")

    def test_flag(self):
        self.assertEqual(self.run_main(), "preserve")
        self.assertEqual(self.run_main("--protection=preserve"), "preserve")
        self.assertEqual(self.run_main("--protection=required"), "required")


if __name__ == "__main__":
    unittest.main()
