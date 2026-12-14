"""PC-wide resource leases (scripts/leases.py, scripts/resource_lease.py), standard-library ``unittest`` only.

Ported from audioSeparation/tests/unit/test_resource_lease.py (pytest); the workbench tests stay in that project.

Every test uses its own lease file and its own policy file in a temporary folder; none touches the real lease file
or the real ``resource_lease.toml``.  Command-line subprocesses get ``RESOURCE_LEASE_FILE`` and
``RESOURCE_LEASE_CONFIG`` pointing there, with every other ``RESOURCE_LEASE_*`` variable removed.

    python -I -m unittest discover -s <this folder> -p "test_resource_lease.py" -v
"""
import contextlib
import io
import json
import os
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import leases  # noqa: E402
from leases import (BUSY_EXIT, ENV_CONFIG, ENV_FILE, LeaseBook, LeaseBusy, LeaseTimeout, Policy,  # noqa: E402
                    command_line, duration, gpu_outside_leases, holder, holder_alive, parent_pids,
                    parse_gpu_processes)

CLI = SCRIPTS / "resource_lease.py"
SLEEP = [sys.executable, "-c", "import time; time.sleep(60)"]
POLICY_TOML = "cpu_threads = 12\ncpu_budget = 10\npoll_s = 0.05\n"


def policy() -> Policy:
    return Policy(cpu_threads=12, cpu_budget=10, poll_s=0.05)


def until(check, limit=20.0):
    end = time.time() + limit
    while time.time() < end:
        value = check()
        if value:
            return value
        time.sleep(0.05)
    raise AssertionError("condition not reached")


def isolated_env(tmp: Path) -> dict:
    """``os.environ`` without any ``RESOURCE_LEASE_*`` (the runner may itself run under a lease), pointed at ``tmp``."""
    config = tmp / "resource_lease.toml"
    if not config.is_file():
        config.write_text(POLICY_TOML, encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("RESOURCE_LEASE_")}
    env[ENV_FILE] = str(tmp / "leases.json")
    env[ENV_CONFIG] = str(config)
    return env


def cli(tmp: Path, *args, **kw) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(CLI), *args], env=isolated_env(tmp), capture_output=True, text=True,
                          encoding="utf-8", timeout=60, **kw)


def _reap(proc: subprocess.Popen) -> None:
    """Cleanup: end a process this test started and close its pipes."""
    if proc.poll() is None:
        proc.kill()
    try:
        proc.wait(timeout=20)
    except subprocess.TimeoutExpired:
        pass
    for stream in (proc.stdin, proc.stdout, proc.stderr):
        if stream:
            stream.close()


def _kill_pid(h: dict) -> None:
    """Cleanup: end a process known only by pid, if it is still the same process (not a reused pid)."""
    if holder_alive(h):
        try:
            os.kill(h["pid"], signal.SIGTERM)
        except OSError:
            pass


class LeaseTestCase(unittest.TestCase):
    def make_tmp(self) -> Path:
        d = tempfile.TemporaryDirectory(prefix="resource_lease_test_", ignore_cleanup_errors=True)
        self.addCleanup(d.cleanup)          # registered first, so it runs after the process cleanups
        return Path(d.name)

    def setUp(self):
        self.tmp = self.make_tmp()

    def make_book(self, tmp: Path = None) -> LeaseBook:
        return LeaseBook((tmp or self.tmp) / "leases.json", policy())

    @property
    def book(self) -> LeaseBook:
        if not hasattr(self, "_book"):
            self._book = self.make_book()
        return self._book

    def popen(self, args, **kw) -> subprocess.Popen:
        proc = subprocess.Popen(args, **kw)
        self.addCleanup(_reap, proc)
        return proc

    def kill_later(self, pid: int) -> None:
        self.addCleanup(_kill_pid, holder(pid))

    def status(self, tmp: Path) -> dict:
        r = cli(tmp, "status", "--json", "--no-gpu-check")
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)


# -- concurrent requests ---------------------------------------------------------------------------------------------

RACE = """
import sys, time
sys.path.insert(0, sys.argv[1])
from leases import LeaseBook, LeaseBusy, Policy
book = LeaseBook(sys.argv[2], Policy(12, 10, 0.05))
start = float(sys.argv[3])
time.sleep(max(0.0, start - time.time() - 0.02))
while time.time() < start:
    pass
try:
    book.acquire(sys.argv[4], cpu=int(sys.argv[5]), gpu=sys.argv[6] == "1", pids=[int(sys.argv[7])], wait=False)
    print("granted")
except LeaseBusy:
    print("busy")
"""


class ConcurrentRequestsTest(LeaseTestCase):
    def test_concurrent_requests_never_overfill(self):
        """Processes that ask at the same moment: one GPU lease, and CPU leases within the budget of 10."""
        for n, cpu, gpu, granted in [(8, 1, True, 1), (7, 3, False, 3)]:
            with self.subTest(n=n, cpu=cpu, gpu=gpu, granted=granted):
                tmp = self.make_tmp()
                path = tmp / "leases.json"
                start = time.time() + 2.0
                procs = [self.popen([sys.executable, "-c", RACE, str(SCRIPTS), str(path), str(start), f"r{i}",
                                     str(cpu), "1" if gpu else "0", str(os.getpid())],
                                    env=isolated_env(tmp), stdout=subprocess.PIPE, text=True) for i in range(n)]
                out = [p.communicate(timeout=60)[0].strip() for p in procs]
                self.assertEqual(sorted(out), ["busy"] * (n - granted) + ["granted"] * granted)
                snap = LeaseBook(path, policy()).snapshot()
                self.assertEqual(len(snap["held"]), granted)
                self.assertEqual(snap["cpu_used"], granted * cpu)
                self.assertLessEqual(snap["cpu_used"], 10)
                self.assertLessEqual(snap["gpu_used"], 1)


# -- dead holders ------------------------------------------------------------------------------------------------------

class DeadHoldersTest(LeaseTestCase):
    def test_lease_of_a_dead_process_is_removed(self):
        book = self.book
        proc = self.popen(SLEEP)
        try:
            lease = book.acquire("job", cpu=4, gpu=True, pids=[proc.pid])
            self.assertEqual([x["id"] for x in book.snapshot()["held"]], [lease["id"]])
            with self.assertRaises(LeaseBusy):
                book.acquire("other", gpu=True, wait=False)
        finally:
            proc.kill()
            proc.wait(timeout=20)
        self.assertEqual(book.snapshot()["held"], [])
        self.assertTrue(book.acquire("other", gpu=True, wait=False)["gpu"])
        events = [json.loads(x)["event"] for x in book.log_path.read_text(encoding="utf-8").splitlines()]
        self.assertIn("ended", events)

    def test_reused_pid_does_not_keep_a_lease(self):
        """The pid is alive (this test) but it is not the process that took the lease: its creation time differs."""
        book = self.book
        self.assertTrue(holder_alive(holder(os.getpid())))
        self.assertFalse(holder_alive({"pid": os.getpid(), "created": 1.0}))
        lease = book.acquire("old", cpu=2)
        data = json.loads(book.path.read_text(encoding="utf-8"))
        data["leases"][0]["holders"] = [{"pid": os.getpid(), "created": 1.0}]
        book.path.write_text(json.dumps(data), encoding="utf-8")
        self.assertIsNone(book.get(lease["id"]))
        self.assertEqual(book.snapshot()["held"], [])

    def test_lease_without_holder_ends_at_its_expected_time(self):
        book = self.book
        lease = book.acquire("bench", cpu=10, pids=[], expect_s=0.3)
        self.assertEqual(lease["holders"], [])
        self.assertEqual(book.snapshot()["cpu_used"], 10)
        time.sleep(0.5)
        self.assertEqual(book.snapshot()["held"], [])


# -- budget ------------------------------------------------------------------------------------------------------------

class BudgetTest(LeaseTestCase):
    def test_over_budget_is_refused_without_wait(self):
        book = self.book
        big = book.acquire("big", cpu=8)
        with self.assertRaises(LeaseBusy) as exc:
            book.acquire("more", cpu=3, wait=False)
        self.assertIn("big", str(exc.exception))
        self.assertIn("8/10", str(exc.exception))
        self.assertEqual(book.acquire("fits", cpu=2, wait=False)["cpu"], 2)            # 8 + 2 = budget
        with self.assertRaises(LeaseTimeout):
            book.acquire("late", cpu=1, timeout_s=0.3)
        self.assertEqual(book.snapshot()["waiting"], [])                    # a request that gave up leaves no entry
        self.assertTrue(book.release(big["id"]))
        self.assertFalse(book.release(big["id"]))

    def test_waiting_request_starts_when_the_lease_is_released(self):
        book = self.book
        big = book.acquire("big", cpu=8)
        got = {}
        t = threading.Thread(target=lambda: got.update(lease=book.acquire("waits", cpu=4)), daemon=True)
        t.start()
        until(lambda: book.snapshot()["waiting"])
        self.assertEqual([x["name"] for x in book.snapshot()["waiting"]], ["waits"])
        self.assertNotIn("lease", got)
        book.release(big["id"])
        t.join(timeout=20)
        self.assertEqual(got["lease"]["state"], "held")
        self.assertEqual(book.snapshot()["cpu_used"], 4)
        self.assertEqual(book.snapshot()["waiting"], [])

    def test_waiting_request_keeps_its_place(self):
        """An earlier waiter reserves what it asked for; a later request for other resources still goes ahead."""
        book = self.book
        gpu = book.acquire("gpu job", cpu=2, gpu=True)
        got = {}
        t = threading.Thread(target=lambda: got.update(lease=book.acquire("next gpu", cpu=4, gpu=True)), daemon=True)
        t.start()
        until(lambda: book.snapshot()["waiting"])
        with self.assertRaises(LeaseBusy) as exc:                           # 10 - 2 held - 4 reserved < 5
            book.acquire("cpu 5", cpu=5, wait=False)
        self.assertIn("next gpu", str(exc.exception))
        small = book.acquire("cpu 4", cpu=4, wait=False)                    # fits beside the reservation
        book.release(gpu["id"])
        t.join(timeout=20)
        self.assertTrue(got["lease"]["gpu"])
        self.assertEqual(book.snapshot()["cpu_used"], 8)
        book.release(small["id"])

    def test_invalid_requests(self):
        for kw in [{"cpu": 11}, {"cpu": -1}, {"cpu": 0}, {"cpu": True}, {"cpu": 1, "pids": []},
                   {"cpu": 1, "expect_s": 0}]:
            with self.subTest(kw=kw):
                book = self.make_book(self.make_tmp())
                with self.assertRaises(ValueError):
                    book.acquire("bad", **kw)
                self.assertEqual(book.snapshot()["held"], [])

    def test_durations(self):
        for text, seconds in [("90", 90), ("90s", 90), ("30m", 1800), ("2h", 7200), ("1h30m", 5400), ("1.5h", 5400)]:
            with self.subTest(text=text):
                self.assertEqual(duration(text), seconds)

    def test_bad_durations(self):
        for text in ["", "abc", "2d", "0", "1h x"]:
            with self.subTest(text=text):
                with self.assertRaises(Exception):
                    duration(text)

    def test_broken_lease_file_is_kept_aside(self):
        book = self.book
        book.path.write_text("{not json", encoding="utf-8")
        with contextlib.redirect_stderr(io.StringIO()):                     # the module says it moved the file
            self.assertEqual(book.snapshot()["held"], [])
        self.assertTrue(list(book.path.parent.glob("leases.json.bad-*")))


# -- command line ------------------------------------------------------------------------------------------------------

class CommandLineTest(LeaseTestCase):
    def test_run_passes_the_exit_code_and_releases(self):
        """3221226505 = 0xC0000409, how CUDA training ends on this PC."""
        for code in [0, 7] + ([3221226505] if os.name == "nt" else []):
            with self.subTest(code=code):
                tmp = self.make_tmp()
                r = cli(tmp, "run", "--name", "t", "--cpu", "3", "--", sys.executable, "-c",
                        "import os, sys; print(os.environ['RESOURCE_LEASE_CPU'], os.environ['RESOURCE_LEASE_GPU']); "
                        f"sys.exit({code})")
                self.assertEqual(r.returncode, code, r.stderr)
                self.assertEqual(r.stdout.split(), ["3", "0"])
                self.assertEqual(self.status(tmp)["held"], [])

    def test_run_refuses_or_waits_while_the_gpu_is_leased(self):
        tmp = self.tmp
        r = cli(tmp, "acquire", "--name", "hold", "--gpu", "--pid", str(os.getpid()))
        self.assertEqual(r.returncode, 0, r.stderr)
        lid = r.stdout.strip()
        r = cli(tmp, "run", "--gpu", "--no-wait", "--", sys.executable, "-c", "print('ran')")
        self.assertEqual(r.returncode, BUSY_EXIT)
        self.assertNotIn("ran", r.stdout)
        self.assertIn("hold", r.stderr)
        t = time.time()
        r = cli(tmp, "run", "--gpu", "--timeout", "1s", "--", sys.executable, "-c", "print('ran')")
        self.assertEqual(r.returncode, BUSY_EXIT)
        self.assertNotIn("ran", r.stdout)
        self.assertGreaterEqual(time.time() - t, 1.0)
        self.assertEqual(self.status(tmp)["waiting"], [])
        self.assertEqual(cli(tmp, "release", lid).returncode, 0)
        self.assertEqual(cli(tmp, "release", lid).returncode, 1)
        r = cli(tmp, "run", "--gpu", "--no-wait", "--", sys.executable, "-c", "print('ran')")
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout.strip(), "ran")

    def test_waiting_run_starts_after_release(self):
        tmp = self.tmp
        lid = cli(tmp, "acquire", "--name", "hold", "--cpu", "10", "--pid", str(os.getpid())).stdout.strip()
        p = self.popen([sys.executable, str(CLI), "run", "--cpu", "2", "--", sys.executable, "-c", "print('ran')"],
                       env=isolated_env(tmp), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                       encoding="utf-8")
        until(lambda: self.status(tmp)["waiting"])
        self.assertIsNone(p.poll())
        self.assertEqual(cli(tmp, "release", lid).returncode, 0)
        out, err = p.communicate(timeout=60)
        self.assertEqual(p.returncode, 0)
        self.assertEqual(out.strip(), "ran")
        self.assertIn("hold", err)                                          # it said what it waited for

    def test_lease_stays_with_the_command_when_the_wrapper_dies(self):
        tmp = self.tmp
        wrapper = self.popen([sys.executable, str(CLI), "run", "--gpu", "--", *SLEEP], env=isolated_env(tmp),
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        held = until(lambda: [x for x in self.status(tmp)["held"] if len(x["holders"]) == 2])
        child = held[0]["holders"][1]["pid"]
        self.kill_later(child)
        try:
            wrapper.kill()                              # only the wrapper; the command keeps running
            wrapper.wait(timeout=20)
            self.assertEqual([x["id"] for x in self.status(tmp)["held"]], [held[0]["id"]])
        finally:
            try:
                os.kill(child, signal.SIGTERM)
            except OSError:
                pass
        until(lambda: self.status(tmp)["held"] == [])

    def test_nested_run_uses_the_outer_lease(self):
        """A command run under a lease that itself calls run must not wait for its own parent (GPU)."""
        r = cli(self.tmp, "run", "--gpu", "--no-wait", "--", sys.executable, str(CLI), "run", "--gpu", "--no-wait",
                "--", sys.executable, "-c", "print('inner')")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), "inner", r.stderr)

    def test_acquire_needs_a_holder_or_an_end(self):
        r = cli(self.tmp, "acquire", "--name", "x", "--cpu", "2")
        self.assertEqual(r.returncode, 2)
        self.assertEqual(self.status(self.tmp)["held"], [])


# -- GPU work outside leases -----------------------------------------------------------------------------------------

SMI_XML = b"""<?xml version="1.0" ?>
<!DOCTYPE nvidia_smi_log SYSTEM "nvsmi_device_v12.dtd">
<nvidia_smi_log>
 <gpu id="00000000:06:00.0"><processes>
  <process_info><pid>8256</pid><type>C+G</type><process_name>C:\\Windows\\explorer.exe</process_name></process_info>
  <process_info><pid>9740</pid><type>C</type><process_name>C:\\Python314\\python.exe</process_name></process_info>
  <process_info><pid>N/A</pid><type>C</type><process_name>?</process_name></process_info>
 </processes></gpu>
 <gpu id="00000000:07:00.0"><processes>
  <process_info><pid>9740</pid><type>C</type><process_name>C:\\Python314\\python.exe</process_name></process_info>
 </processes></gpu>
</nvidia_smi_log>
"""


def lease_rec(lease_id, gpu, *pids):
    return {"id": lease_id, "gpu": gpu, "holders": [{"pid": p, "created": 0.0} for p in pids]}


class GpuOutsideLeasesTest(LeaseTestCase):
    def test_nvidia_smi_processes_are_read(self):
        self.assertEqual(parse_gpu_processes(SMI_XML),
                         [{"pid": 8256, "type": "C+G", "name": "C:\\Windows\\explorer.exe"},
                          {"pid": 9740, "type": "C", "name": "C:\\Python314\\python.exe"}])
        self.assertIsNone(parse_gpu_processes(b"no xml"))

    def test_gpu_work_is_matched_to_leases_through_parents(self):
        """CUDA processes count as leased when they or a parent hold a GPU lease; windowed apps (C+G) are not listed."""
        born = {100: 1000.0, 10: 900.0, 1: 1.0, 200: 1000.0, 20: 800.0, 300: 1000.0, 400: 1000.0, 40: 900.0,
                500: 1000.0, 50: 2000.0, 700: 1000.0, 800: 1000.0, 80: 950.0}
        procs = [{"pid": p, "type": t, "name": f"p{p}.exe"} for p, t in
                 [(100, "C"), (200, "C"), (300, "C+G"), (400, "C"), (500, "C"), (600, "C"), (700, "C"), (800, "C")]]
        parents = {100: 10, 10: 1, 200: 20, 300: 1, 400: 40, 500: 50, 700: 1, 800: 80, 80: 10}
        held = [lease_rec("gpu-lease", True, 10, 50, 700), lease_rec("cpu-lease", False, 40, 80)]
        rows = gpu_outside_leases(held, procs, parents, created=born.get, command=lambda pid: f"cmd {pid}")
        # 100: parent holds the GPU lease; 200: no lease; 400: only a CPU lease; 500: its parent pid now belongs to a
        # process that started later, so it is not the parent; 600: ended (no creation time); 700: holds the lease
        # itself; 800: its parent holds a CPU lease, but the grandparent holds the GPU lease
        self.assertEqual([(r["pid"], r["lease"]) for r in rows], [(200, None), (400, "cpu-lease"), (500, None)])
        self.assertEqual(rows[0]["command"], "cmd 200")
        self.assertEqual(rows[0]["started"], 1000.0)

    def test_parents_and_command_lines_of_real_processes(self):
        """The parent walk and the command line work on this OS: a grandchild of a lease holder is covered."""
        code = ("import subprocess, sys, time; p = subprocess.Popen([sys.executable, '-c', "
                "'import time; time.sleep(60)  # marker-7f3']); print(p.pid, flush=True); time.sleep(60)")
        child = self.popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True)
        grandchild = None
        try:
            grandchild = int(child.stdout.readline())
            self.kill_later(grandchild)
            parents = parent_pids()
            self.assertNotIn(parents.get(grandchild), (None, 0, grandchild))
            self.assertIn("marker-7f3", command_line(grandchild) or "")
            procs = [{"pid": grandchild, "type": "C", "name": "python"}]
            self.assertEqual(gpu_outside_leases([lease_rec("L", True, child.pid)], procs, parents), [])
            rows = gpu_outside_leases([lease_rec("L", False, child.pid)], procs, parents)
            self.assertEqual([(r["pid"], r["lease"]) for r in rows], [(grandchild, "L")])
            self.assertIn("marker-7f3", rows[0]["command"])
        finally:
            for pid in (grandchild, child.pid):
                if pid:
                    try:
                        os.kill(pid, signal.SIGTERM)
                    except OSError:
                        pass
            child.wait(timeout=30)

    def test_status_lists_gpu_work_outside_leases(self):
        path = self.tmp / "leases.json"
        env = mock.patch.dict(os.environ, isolated_env(self.tmp), clear=True)     # the lease and policy files in tmp
        env.start()
        self.addCleanup(env.stop)
        me = os.getpid()

        def main(argv):
            """``leases.main`` with stdout and stderr captured (capsys)."""
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = leases.main(argv)
            return code, out.getvalue()

        with mock.patch.object(leases, "gpu_processes", lambda: [{"pid": me, "type": "C", "name": "python.exe"}]):
            code, out = main(["status"])
            self.assertEqual(code, 0)
            line = next(x for x in out.splitlines() if x.strip().startswith(str(me)))
            self.assertIn("없음", line)
            self.assertIn("python", line)

            lease = LeaseBook(path, policy()).acquire("cpu only", cpu=1, pids=[me], wait=False)
            code, out = main(["status", "--json"])
            self.assertEqual(code, 0)
            self.assertEqual([(x["pid"], x["lease"]) for x in json.loads(out)["gpu_outside"]], [(me, lease["id"])])

            LeaseBook(path, policy()).acquire("gpu", cpu=1, gpu=True, pids=[me], wait=False)
            code, out = main(["status"])
            self.assertEqual(code, 0)
            self.assertIn("CUDA 프로세스): 없음", out)

        with mock.patch.object(leases, "gpu_processes", lambda: None):
            code, out = main(["status"])
            self.assertEqual(code, 0)
            self.assertIn("확인 못 함", out)

        with mock.patch.object(leases, "gpu_processes", lambda: self.fail("nvidia-smi asked despite --no-gpu-check")):
            code, out = main(["status", "--no-gpu-check"])
            self.assertEqual(code, 0)
            self.assertNotIn("예약 밖 GPU", out)


if __name__ == "__main__":
    unittest.main()
