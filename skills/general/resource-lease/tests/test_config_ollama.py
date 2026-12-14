"""Workspace config (resource_lease.toml) and Ollama leases of the shared resource-lease tool.

Every test uses its own temp lease file and config; none touches the PC's real ones.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import unittest
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import leases  # noqa: E402
from leases import (ENV_CONFIG, ENV_FILE, LeaseBook, Policy, gpu_outside_leases, is_ollama_process,  # noqa: E402
                    load_settings, find_config, unload_ollama)

CLI = SCRIPTS / "resource_lease.py"


class FakeOllama:
    """A tiny Ollama: ``/api/ps`` lists ``loaded``; ``keep_alive: 0`` drops a model; ``embed_only`` refuse generate."""

    def __init__(self, loaded=(), embed_only=(), stubborn=()):
        self.loaded, self.embed_only, self.stubborn = list(loaded), set(embed_only), set(stubborn)
        self.calls = []
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _send(self, code, body):
                raw = json.dumps(body).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self):
                fake.calls.append(("GET", self.path, None))
                if self.path == "/api/ps":
                    return self._send(200, {"models": [{"name": n, "model": n} for n in fake.loaded]})
                self._send(404, {"error": "not found"})

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                fake.calls.append(("POST", self.path, body))
                name = body.get("model")
                if self.path == "/api/generate" and name in fake.embed_only:
                    return self._send(400, {"error": f'"{name}" does not support generate'})
                if self.path in ("/api/generate", "/api/embed") and body.get("keep_alive") == 0:
                    if name not in fake.stubborn and name in fake.loaded:
                        fake.loaded.remove(name)
                    return self._send(200, {"model": name, "done": True})
                self._send(400, {"error": "unexpected"})

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


class TempCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        env = {k: v for k, v in os.environ.items() if not k.startswith("RESOURCE_LEASE_")}
        patcher = mock.patch.dict(os.environ, env, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def fake(self, **kw):
        f = FakeOllama(**kw)
        self.addCleanup(f.close)
        return f

    def cli(self, *args, config=None):
        env = {k: v for k, v in os.environ.items() if not k.startswith("RESOURCE_LEASE_")}
        env[ENV_FILE] = str(self.tmp / "leases.json")
        env[ENV_CONFIG] = str(config or write(self.tmp / "cfg" / "resource_lease.toml",
                                                'cpu_threads = 12\ncpu_budget = 10\npoll_s = 0.05\n'))
        return subprocess.run([sys.executable, str(CLI), *args], env=env, capture_output=True, text=True,
                              encoding="utf-8", timeout=120)


class TestConfig(TempCase):
    def test_env_config_wins(self):
        cfg = write(self.tmp / "elsewhere.toml", "cpu_threads = 8\n")
        self.assertEqual(find_config(self.tmp, {ENV_CONFIG: str(cfg)}), cfg)

    def test_nearest_config_above_the_working_directory(self):
        root = write(self.tmp / "ws" / "resource_lease.toml", "cpu_threads = 8\n")
        project = self.tmp / "ws" / "proj" / "sub"
        project.mkdir(parents=True)
        self.assertEqual(find_config(project, {}), root)

    def test_settings_from_toml(self):
        cfg = write(self.tmp / "ws" / "resource_lease.toml",
                    'lease_file = "runtime/leases.json"\ncpu_threads = 8\ncpu_budget = 6\npoll_s = 0.5\n'
                    '[ollama]\nurl = "http://127.0.0.1:12345/"\n')
        s = load_settings(cfg)
        self.assertEqual(s["lease_file"], cfg.parent / "runtime" / "leases.json")     # relative to the config
        self.assertEqual((s["policy"].cpu_threads, s["policy"].cpu_budget, s["policy"].poll_s), (8, 6, 0.5))
        self.assertEqual(s["ollama_url"], "http://127.0.0.1:12345")

    def test_env_lease_file_overrides_the_config(self):
        cfg = write(self.tmp / "resource_lease.toml", 'lease_file = "E:/x/leases.json"\n')
        with mock.patch.dict(os.environ, {ENV_FILE: str(self.tmp / "mine.json")}):
            self.assertEqual(load_settings(cfg)["lease_file"], self.tmp / "mine.json")

    def test_defaults_without_a_config(self):
        with mock.patch.object(leases, "find_config", return_value=None):      # a PC without a workspace policy
            s = load_settings()
        self.assertIsNone(s["config"])
        self.assertEqual(s["lease_file"], leases.DEFAULT_FILE)
        self.assertEqual(s["ollama_url"], leases.DEFAULT_OLLAMA)
        self.assertGreaterEqual(s["policy"].cpu_threads, s["policy"].cpu_budget)

    def test_named_config_that_is_missing_is_refused(self):
        missing = self.tmp / "missing.toml"
        with self.assertRaises(ValueError):
            load_settings(missing)
        with mock.patch.dict(os.environ, {ENV_CONFIG: str(missing)}), self.assertRaises(ValueError):
            load_settings()

    def test_cli_with_a_missing_config_stops_before_touching_any_lease_file(self):
        missing = self.tmp / "missing.toml"
        for args in (["status", "--json", "--no-gpu-check"], ["run", "--cpu", "1", "--", sys.executable, "-c", "pass"]):
            with self.subTest(args=args[0]):
                env = {k: v for k, v in os.environ.items() if not k.startswith("RESOURCE_LEASE_")}
                env[ENV_CONFIG] = str(missing)
                env["USERPROFILE"] = env["HOME"] = str(self.tmp / "home")        # where the default file would go
                r = subprocess.run([sys.executable, str(CLI), *args], env=env, capture_output=True, text=True,
                                   encoding="utf-8", timeout=60)
                self.assertEqual(r.returncode, 2, r.stderr)
                self.assertIn("설정 파일이 없음", r.stderr)
                self.assertFalse((self.tmp / "home").exists())
        r = self.cli("status", "--json", "--no-gpu-check", config=missing)
        self.assertEqual(r.returncode, 2, r.stderr)

    def test_bad_budget_is_refused(self):
        cfg = write(self.tmp / "resource_lease.toml", "cpu_threads = 4\ncpu_budget = 9\n")
        with self.assertRaises(ValueError):
            load_settings(cfg)

    def test_status_names_the_config(self):
        cfg = write(self.tmp / "cfg2" / "resource_lease.toml", "cpu_threads = 12\ncpu_budget = 10\npoll_s = 0.05\n")
        r = self.cli("status", "--json", "--no-gpu-check", config=cfg)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(Path(json.loads(r.stdout)["config"]), cfg)


class TestOllamaUnload(TempCase):
    def test_unloads_every_model_and_waits(self):
        f = self.fake(loaded=["qwen3:8b", "bge-m3"], embed_only=["bge-m3"])
        self.assertEqual(unload_ollama(f.url, timeout_s=5), ["qwen3:8b", "bge-m3"])
        self.assertEqual(f.loaded, [])
        self.assertIn(("POST", "/api/embed", {"model": "bge-m3", "input": [], "keep_alive": 0}), f.calls)

    def test_nothing_loaded(self):
        f = self.fake()
        self.assertEqual(unload_ollama(f.url, timeout_s=5), [])

    def test_model_that_stays_is_reported(self):
        f = self.fake(loaded=["qwen3:14b"], stubborn=["qwen3:14b"])
        with self.assertRaises(TimeoutError):
            unload_ollama(f.url, timeout_s=0.3, poll_s=0.05)

    def test_server_down_is_an_os_error(self):
        f = self.fake()
        url = f.url
        f.close()
        with self.assertRaises(OSError):
            unload_ollama(url, timeout_s=1)

    def test_ollama_lease_must_take_the_gpu(self):
        book = LeaseBook(self.tmp / "leases.json", Policy(12, 10, 0.05))
        with self.assertRaises(ValueError):
            book.acquire("x", cpu=1, gpu=False, ollama="http://127.0.0.1:11434")
        lease = book.acquire("y", cpu=1, gpu=True, ollama="http://127.0.0.1:11434")
        self.assertEqual(book.get(lease["id"])["ollama"], "http://127.0.0.1:11434")


class TestOllamaCli(TempCase):
    def test_run_unloads_before_it_releases(self):
        f = self.fake(loaded=["qwen3:8b"])
        code = ("import json, os, urllib.request; "
                "print(os.environ['RESOURCE_LEASE_GPU'], flush=True)")
        r = self.cli("run", "--name", "t", "--gpu", "--ollama", f.url, "--cpu", "1", "--", sys.executable, "-c", code)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), "1")
        self.assertEqual(f.loaded, [])
        self.assertIn("qwen3:8b", r.stderr)                       # says what it unloaded
        held = json.loads(self.cli("status", "--json", "--no-gpu-check").stdout)["held"]
        self.assertEqual(held, [])

    def test_run_keeps_the_exit_code_when_ollama_is_down(self):
        f = self.fake()
        url = f.url
        f.close()
        r = self.cli("run", "--gpu", "--ollama", url, "--", sys.executable, "-c", "import sys; sys.exit(3)")
        self.assertEqual(r.returncode, 3, r.stderr)
        self.assertIn("건너뜀", r.stderr)

    def test_run_without_ollama_leaves_models_alone(self):
        f = self.fake(loaded=["qwen3:8b"])
        r = self.cli("run", "--gpu", "--", sys.executable, "-c", "pass")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(f.loaded, ["qwen3:8b"])

    def test_ollama_needs_gpu(self):
        r = self.cli("run", "--ollama", "--", sys.executable, "-c", "pass")
        self.assertEqual(r.returncode, 2)

    def test_release_unloads_an_ollama_lease(self):
        f = self.fake(loaded=["qwen3:8b"])
        r = self.cli("acquire", "--name", "a", "--gpu", "--ollama", f.url, "--expect", "10m")
        self.assertEqual(r.returncode, 0, r.stderr)
        r = self.cli("release", r.stdout.strip())
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(f.loaded, [])


class TestOllamaCoverage(unittest.TestCase):
    RUNNER = {"pid": 500, "type": "C", "name": r"E:\Ollama\lib\ollama\llama-server.exe"}
    OTHER = {"pid": 600, "type": "C", "name": r"C:\proj\.venv\Scripts\python.exe"}

    @staticmethod
    def outside(held, procs):
        return [r["pid"] for r in gpu_outside_leases(held, procs, parents={}, created=lambda pid: 1000.0,
                                                     command=lambda pid: None)]

    def test_runner_is_covered_by_an_ollama_gpu_lease(self):
        held = [{"id": "L1", "gpu": True, "cpu": 2, "ollama": "http://127.0.0.1:11434", "holders": [{"pid": 1}]}]
        self.assertEqual(self.outside(held, [self.RUNNER, self.OTHER]), [600])

    def test_runner_is_outside_without_an_ollama_lease(self):
        held = [{"id": "L2", "gpu": True, "cpu": 3, "holders": [{"pid": 1}]}]
        self.assertEqual(self.outside(held, [self.RUNNER]), [500])
        self.assertEqual(self.outside([], [self.RUNNER]), [500])

    def test_ollama_process_names(self):
        for name, cmd, want in [(r"E:\Ollama\lib\ollama\llama-server.exe", None, True),
                                ("ollama.exe", None, True),
                                (r"C:\Users\u\AppData\Local\Programs\Ollama\ollama app.exe", None, True),
                                ("llama-server.exe", r"E:\Ollama\lib\ollama\llama-server.exe --port 1", True),
                                (r"C:\proj\.venv\Scripts\python.exe", "python train.py --ollama-free", False)]:
            with self.subTest(name=name):
                self.assertEqual(is_ollama_process({"name": name}, cmd), want)


if __name__ == "__main__":
    unittest.main()
