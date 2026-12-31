"""Checks before the start, the stall display and the history of ended jobs.  Temporary lease files only.

    python -B -m unittest discover -s <this folder> -p "test_jobs.py" -v
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))

import leases  # noqa: E402
from leases import ENV_CONFIG, ENV_FILE, PRECHECK_EXIT, LeaseBook, Policy  # noqa: E402

CLI = HERE.parent / "scripts" / "resource_lease.py"
OK = [sys.executable, "-c", "print('ran')"]


class Jobs(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name)
        (self.tmp / "resource_lease.toml").write_text("cpu_threads = 12\ncpu_budget = 10\npoll_s = 0.05\n", encoding="utf-8")
        self.env = {k: v for k, v in os.environ.items() if not k.upper().startswith("RESOURCE_LEASE_")}
        self.env.update({ENV_FILE: str(self.tmp / "leases.json"), ENV_CONFIG: str(self.tmp / "resource_lease.toml")})
        self.book = LeaseBook(self.tmp / "leases.json", Policy(12, 10, 0.05))

    def cli(self, *args):
        return subprocess.run([sys.executable, "-B", str(CLI), *map(str, args)], env=self.env, cwd=self.tmp,
                              capture_output=True, text=True, encoding="utf-8", timeout=60)

    def history(self, *args):
        return json.loads(self.cli("history", "--json", *args).stdout)

    def test_missing_input_or_full_disk_stops_the_job_before_it_starts(self):
        for args, reason in ((["--need", "no-such-file"], "no-such-file"), (["--need-free", "900000TB"], "디스크 여유 부족")):
            with self.subTest(args=args):
                r = self.cli("run", *args, "--", *OK)
                self.assertEqual(r.returncode, PRECHECK_EXIT, r.stderr)
                self.assertNotIn("ran", r.stdout)
                self.assertIn(reason, r.stderr)
        self.assertEqual(self.book.snapshot()["held"], [])

    def test_job_starts_when_the_checks_pass(self):
        r = self.cli("run", "--need", CLI, "--need-free", f"{self.tmp / 'not-made-yet'}=1MB", "--", *OK)
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "ran"), r.stderr)

    def test_sizes(self):
        self.assertEqual(leases.size_bytes("20GB"), 20 * 1024 ** 3)
        self.assertEqual(leases.free_space_need("D:/a=b=1.5g"), ("D:/a=b", int(1.5 * 1024 ** 3)))
        for bad in ("20", "0GB", "GB", "5KB"):
            with self.assertRaises(argparse.ArgumentTypeError):
                leases.size_bytes(bad)

    def test_status_flags_a_job_without_new_output(self):
        log = self.tmp / "out" / "train.log"
        log.parent.mkdir()
        log.write_text("x", encoding="utf-8")
        lease = self.book.acquire("train", 1, extra={"watch": [str(log.parent)], "stall_s": 600.0})
        now = lease["started_at"] + 3600
        for age, stalled in ((60, False), (1800, True)):
            with self.subTest(age=age):
                for path in (log, log.parent):
                    os.utime(path, (now - age, now - age))
                snap = self.book.snapshot()
                snap["now"] = now
                leases.add_activity(snap["held"], now)
                self.assertAlmostEqual(snap["held"][0]["idle_s"], age, delta=2)
                self.assertEqual("멈춤 의심" in leases.format_status(snap), stalled)

    def test_time_before_the_start_is_not_a_stall(self):
        old = self.tmp / "old.log"
        old.write_text("x", encoding="utf-8")
        os.utime(old, (1, 1))
        for watch in (old, self.tmp / "not-written-yet.log"):
            held = [{"watch": [str(watch)], "started_at": time.time() - 5}]
            leases.add_activity(held, time.time())
            self.assertFalse(held[0]["stalled"])

    def test_history_keeps_the_exit_code_and_the_resume_command(self):
        self.cli("run", "--name", "good", "--", *OK)
        self.cli("run", "--name", "bad", "--resume", "python train.py --resume last", "--", sys.executable, "-c",
                 "import sys; sys.exit(3)")
        self.assertEqual([(x["name"], x["exit"]) for x in self.history()], [("good", 0), ("bad", 3)])
        self.assertEqual([x["name"] for x in self.history("--failed")], ["bad"])
        text = self.cli("history", "--failed").stdout
        self.assertIn("종료 코드 3", text)
        self.assertIn("이어서: python train.py --resume last", text)

    def test_a_job_that_died_with_its_wrapper_is_listed(self):
        """After a reboot nothing releases the lease; the next look finds the dead processes."""
        dead = subprocess.Popen([sys.executable, "-c", "pass"])
        dead.wait()
        self.book.acquire("cut", 1, pids=[dead.pid], extra={"kind": "run", "resume": "again"})
        rows = self.history("--failed")
        self.assertEqual([(x["name"], x["event"], x["resume"]) for x in rows], [("cut", "ended", "again")])
        self.assertIn("끊김", self.cli("history").stdout)

    def test_lines_of_the_older_log_are_read(self):
        self.book.log_path.write_text(
            '{"t": "2026-12-01T10:00:00+09:00", "event": "granted", "id": "a", "name": "old", "gpu": true, "cpu": 1, "pids": []}\n'
            '{"t": "2026-12-01T11:00:00+09:00", "event": "released", "id": "a", "name": "old", "gpu": true, "cpu": 1, "pids": []}\n'
            '{"t": "2026-12-01T11', encoding="utf-8")
        self.assertIn("결과 모름", self.cli("history").stdout)
        self.assertEqual(self.history("--failed"), [])


if __name__ == "__main__":
    unittest.main()
