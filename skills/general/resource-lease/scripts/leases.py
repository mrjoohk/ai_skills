"""Machine-wide resource leases, so that sessions sharing one PC do not run long CPU or GPU work on top of each other.

One JSON file (``lease_file`` in the PC's ``resource_lease.toml``) lists the leases of the whole PC.  A lease takes
the GPU (one holder at a time) and/or a number of CPU threads (all leases together stay within ``cpu_budget``).
Every project on the PC uses the same file; the code lives in the shared ai_skills library (skill ``resource-lease``),
the policy in ``resource_lease.toml`` at the workspace root (see ``find_config``).

* A lease lives while one of its holder processes lives.  A holder is a pid plus the creation time of that process,
  so a reused pid does not keep a dead lease.  A lease without holders lives until its expected end.
* Every read and write happens under an OS lock on ``<lease_file>.lock`` (the OS drops it when the process dies),
  and the file is replaced atomically.  Dead leases are removed by whoever looks next.
* A request that does not fit waits in a queue.  A waiting request reserves what it asked for, so later requests
  cannot starve it; a later request that needs other resources still goes ahead.
* ``status`` also asks nvidia-smi which CUDA processes run, and lists those that no GPU lease covers, so GPU work
  started without a lease is visible (it is not blocked: a lease cannot stop a process that never asked).
* Ollama: the GPU work of an Ollama client runs in the Ollama server's runner, not in the client, and the server keeps
  a model in VRAM for minutes after the last request.  A GPU lease taken with ``ollama`` (``run --gpu --ollama``)
  therefore covers the Ollama runner in ``status`` and unloads every loaded model before the lease ends.

* ``run --watch <path>`` names what the job writes.  ``status`` then shows how long nothing new was written and flags
  a job that looks stalled.  It only reports: nothing here ever stops a job.
* The log beside the lease file keeps how each job ended and its ``--resume`` command, so ``history --failed`` lists
  the jobs to look at after a crash or a reboot.

Command line: ``resource_lease.py status | run -- <command> | acquire | release | history`` (see ``main``).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, Iterator, List, Optional, Sequence, Tuple

CONFIG_NAME = "resource_lease.toml"  # the PC policy, at the workspace root (beside the ai_skills checkout)
DEFAULT_FILE = Path.home() / ".resource_lease" / "leases.json"     # when no config names a lease file
DEFAULT_OLLAMA = "http://127.0.0.1:11434"
GPU_SLOTS = 1                       # policy: the GPU is leased to one holder at a time
ENV_FILE, ENV_ID, ENV_CPU, ENV_GPU = "RESOURCE_LEASE_FILE", "RESOURCE_LEASE_ID", "RESOURCE_LEASE_CPU", "RESOURCE_LEASE_GPU"
ENV_CONFIG = "RESOURCE_LEASE_CONFIG"
BUSY_EXIT = 75                      # exit code: not granted (``--no-wait``) or the wait timed out
PRECHECK_EXIT = 76                  # exit code: an input is missing or a disk is too full, so the job was not started
STALL_S = 15 * 60.0                 # with --watch: no new output for this long looks stalled
LOG_MAX_BYTES = 2_000_000
OLLAMA_UNLOAD_S = 60.0              # how long to wait for Ollama to empty the VRAM before a lease ends


END_EVENTS = ("released", "ended", "expired")       # log events that end a held lease


class LeaseError(RuntimeError):
    """The lease file cannot be used."""


class LeaseBusy(Exception):
    """The request does not fit now."""

    def __init__(self, blockers: Sequence[str]):
        self.blockers = list(blockers)
        super().__init__("; ".join(self.blockers))


class LeaseTimeout(LeaseBusy):
    """The request still did not fit when the wait ran out."""


@dataclass(frozen=True)
class Policy:
    cpu_threads: int
    cpu_budget: int
    poll_s: float = 2.0

    def __post_init__(self):
        if not 1 <= self.cpu_budget <= self.cpu_threads:
            raise ValueError(f"cpu_budget must be in [1, cpu_threads={self.cpu_threads}], got {self.cpu_budget}")
        if self.poll_s <= 0:
            raise ValueError("poll_s must be positive")


def find_config(start: Optional[Path] = None, environ: Optional[Dict[str, str]] = None) -> Optional[Path]:
    """The PC policy file: ``RESOURCE_LEASE_CONFIG``, else the nearest ``resource_lease.toml`` above the working
    directory, else the one beside this ai_skills checkout (the workspace root).  None when there is none."""
    environ = os.environ if environ is None else environ
    if environ.get(ENV_CONFIG):
        return Path(environ[ENV_CONFIG])
    start = Path(start or Path.cwd()).resolve()
    here = Path(__file__).resolve()
    for folder in (*(start, *start.parents), *here.parents):
        candidate = folder / CONFIG_NAME
        if candidate.is_file():
            return candidate
    return None


def read_config(path: Optional[Path]) -> dict:
    """Settings from a TOML file (standard library); a ``.yaml``/``.yml`` file is read with PyYAML (older setups)."""
    if path is None or not Path(path).is_file():
        return {}
    path = Path(path)
    if path.suffix.lower() in (".yaml", ".yml"):
        import yaml
        return yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    import tomllib
    with open(path, "rb") as fh:
        return tomllib.load(fh)


def load_settings(path: Optional[Path] = None) -> dict:
    """``{"config", "lease_file", "policy", "ollama_url"}``; ``RESOURCE_LEASE_FILE`` overrides the lease file.

    A relative ``lease_file`` is taken from the folder of the config file.  A config named explicitly (``path`` or
    ``RESOURCE_LEASE_CONFIG``) must exist: falling back to the defaults would put this session's leases in another
    file than everyone else's, so a missing one raises ``ValueError``.  Only when no config is named and none is found
    are the defaults used (a PC without a workspace policy)."""
    named = path or os.environ.get(ENV_CONFIG)
    path = Path(path) if path else find_config()
    if named and (path is None or not path.is_file()):
        raise ValueError(f"설정 파일이 없음: {path or named} (기본 예약 파일로 넘어가면 예약이 두 파일로 갈라지므로 멈춤)")
    cfg = read_config(path)
    threads = int(cfg.get("cpu_threads") or os.cpu_count() or 1)
    policy = Policy(threads, int(cfg.get("cpu_budget") or max(1, threads - 2)), float(cfg.get("poll_s") or 2.0))
    lease_file = Path(cfg["lease_file"]) if cfg.get("lease_file") else DEFAULT_FILE
    if not lease_file.is_absolute() and path is not None:
        lease_file = path.parent / lease_file
    if os.environ.get(ENV_FILE):
        lease_file = Path(os.environ[ENV_FILE])
    ollama = cfg.get("ollama") if isinstance(cfg.get("ollama"), dict) else {}
    return {"config": path, "lease_file": lease_file, "policy": policy,
            "ollama_url": str(ollama.get("url") or DEFAULT_OLLAMA).rstrip("/")}


def load_config(path: Optional[Path] = None) -> Tuple[Path, Policy]:
    """Lease file and policy (see ``load_settings``)."""
    s = load_settings(path)
    return s["lease_file"], s["policy"]


# -- Ollama --------------------------------------------------------------------------------------------------------

def _ollama_call(url: str, path: str, body: Optional[dict] = None, timeout_s: float = 30.0) -> dict:
    import urllib.request
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(url.rstrip("/") + path, data=data, headers={"Content-Type": "application/json"},
                                 method="GET" if body is None else "POST")
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        raw = resp.read()
    return json.loads(raw) if raw.strip() else {}


def ollama_loaded(url: str) -> List[str]:
    """Names of the models the Ollama server at ``url`` holds in memory now."""
    return [m.get("name") or m.get("model") for m in _ollama_call(url, "/api/ps").get("models", [])]


def unload_ollama(url: str, timeout_s: float = OLLAMA_UNLOAD_S, poll_s: float = 0.5) -> List[str]:
    """Ask Ollama to drop every loaded model (``keep_alive: 0``) and wait until none is left.

    Returns the models that were loaded.  Raises ``OSError`` (or a subclass) when the server cannot be reached, and
    ``TimeoutError`` when models are still loaded after ``timeout_s``."""
    import urllib.error
    names = ollama_loaded(url)
    for name in names:
        try:
            _ollama_call(url, "/api/generate", {"model": name, "keep_alive": 0})
        except urllib.error.HTTPError as exc:   # an embedding-only model may refuse generate; embed unloads it
            exc.close()
            _ollama_call(url, "/api/embed", {"model": name, "input": [], "keep_alive": 0})
    end = time.monotonic() + timeout_s
    while True:
        left = ollama_loaded(url)
        if not left:
            return names
        if time.monotonic() >= end:
            raise TimeoutError(f"Ollama가 {timeout_s:.0f}초 안에 내리지 않은 모델: {', '.join(left)}")
        time.sleep(poll_s)


def is_ollama_process(proc: dict, command: Optional[str] = None) -> bool:
    """An Ollama server or runner process (``ollama.exe``, ``…\\lib\\ollama\\llama-server.exe``)."""
    text = f"{proc.get('name') or ''} {command or ''}".replace("\\", "/").lower()
    return "/ollama" in text or text.startswith("ollama")


# -- processes -----------------------------------------------------------------------------------------------------

_K32 = None


def _kernel32():
    """A private kernel32 handle, so that our argtypes do not change the one other modules use."""
    global _K32
    if _K32 is None:
        import ctypes
        from ctypes import wintypes
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.OpenProcess.argtypes, k.OpenProcess.restype = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD], wintypes.HANDLE
        k.WaitForSingleObject.argtypes, k.WaitForSingleObject.restype = [wintypes.HANDLE, wintypes.DWORD], wintypes.DWORD
        k.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
        k.GetProcessTimes.restype = wintypes.BOOL
        k.CloseHandle.argtypes, k.CloseHandle.restype = [wintypes.HANDLE], wintypes.BOOL
        _K32 = k
    return _K32


def process_created(pid: int) -> Optional[float]:
    """Creation time (Unix seconds) of a running process; 0.0 if it runs but the time is unknown; None if it does not run."""
    if isinstance(pid, bool) or not isinstance(pid, int) or not 0 < pid < 2 ** 32:
        return None
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        k = _kernel32()
        h = k.OpenProcess(0x1000 | 0x00100000, False, pid)        # QUERY_LIMITED_INFORMATION | SYNCHRONIZE
        if not h:
            return 0.0 if ctypes.get_last_error() == 5 else None   # access denied: it exists
        try:
            if k.WaitForSingleObject(h, 0) != 0x102:                # not WAIT_TIMEOUT: it has ended
                return None
            ft = [wintypes.FILETIME() for _ in range(4)]
            if not k.GetProcessTimes(h, *[ctypes.byref(f) for f in ft]):
                return 0.0
            return ((ft[0].dwHighDateTime << 32) + ft[0].dwLowDateTime) / 1e7 - 11644473600.0
        finally:
            k.CloseHandle(h)
    try:
        os.kill(pid, 0)
    except PermissionError:
        return 0.0
    except OSError:
        return None
    try:                                                            # Linux: start time in clock ticks after boot
        ticks = int(Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[19])
        boot = next(int(x.split()[1]) for x in Path("/proc/stat").read_text().splitlines() if x.startswith("btime"))
        return boot + ticks / os.sysconf("SC_CLK_TCK")
    except (OSError, ValueError, IndexError, StopIteration):
        return 0.0


def holder(pid: int) -> dict:
    """A process that keeps a lease alive.  ``created`` -1 means it was not running when recorded."""
    c = process_created(int(pid))
    return {"pid": int(pid), "created": -1.0 if c is None else c}


def holder_alive(h: dict) -> bool:
    created = h.get("created")
    if created == -1.0:
        return False
    now = process_created(h.get("pid"))
    if now is None:
        return False
    return not now or not created or abs(now - created) < 1.0


# -- the book ------------------------------------------------------------------------------------------------------

@dataclass
class Request:
    name: str
    cpu: int
    gpu: bool
    pids: List[int]
    expect_s: Optional[float] = None
    command: Optional[str] = None
    ollama: Optional[str] = None        # Ollama server URL whose runner this GPU lease covers
    extra: Optional[dict] = None        # job facts for status and history: kind, watch, stall_s, resume


def _lock(fd: int, timeout_s: float, name: Path) -> None:
    end = time.monotonic() + timeout_s
    while True:
        try:
            if os.name == "nt":
                import msvcrt
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return
        except OSError:
            if time.monotonic() > end:
                raise LeaseError(f"예약 파일 잠금을 {timeout_s:.0f}초 안에 얻지 못함: {name}") from None
            time.sleep(0.005)


def _unlock(fd: int) -> None:
    if os.name == "nt":
        import msvcrt
        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
    else:
        import fcntl
        fcntl.flock(fd, fcntl.LOCK_UN)


def describe(lease: dict) -> str:
    what = " + ".join((["GPU"] if lease["gpu"] else []) + ([f"CPU {lease['cpu']}"] if lease["cpu"] else []))
    pids = ",".join(str(h["pid"]) for h in lease["holders"]) or "pid 없음"
    return f"{lease['name']} [{lease['id']}, {what}, {pids}]"


class LeaseBook:
    def __init__(self, path: Path, policy: Optional[Policy] = None, lock_timeout_s: float = 15.0):
        self.path = Path(path)
        if policy is None:
            policy = load_config()[1]
        self.policy = policy
        self.lock_path = self.path.with_name(self.path.name + ".lock")
        self.log_path = self.path.with_name(self.path.stem + ".log.jsonl")
        self.lock_timeout_s = lock_timeout_s

    @classmethod
    def from_config(cls, config: Optional[Path] = None, file: Optional[Path] = None) -> "LeaseBook":
        path, policy = load_config(config)
        return cls(file or path, policy)

    # -- storage ---------------------------------------------------------------------------------------------------
    @contextmanager
    def _locked(self) -> Iterator[Tuple[dict, list]]:
        """The lease list with dead entries removed; saved after the block if it changed and nothing was raised."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.lock_path, os.O_RDWR | os.O_CREAT, 0o666)
        try:
            _lock(fd, self.lock_timeout_s, self.lock_path)
            try:
                data = self._load()
                before = json.dumps(data, sort_keys=True)
                log: list = []
                self._prune(data, log)
                yield data, log
                if json.dumps(data, sort_keys=True) != before:
                    self._save(data)
                self._append_log(log)
            finally:
                _unlock(fd)
        finally:
            os.close(fd)

    def _load(self) -> dict:
        try:
            raw = self.path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return {"version": 1, "leases": []}
        try:
            data = json.loads(raw)
            if not isinstance(data, dict) or not isinstance(data.get("leases"), list):
                raise ValueError("no lease list")
            return data
        except ValueError as exc:
            bad = self.path.with_name(f"{self.path.name}.bad-{datetime.now():%Y%m%d-%H%M%S}")
            os.replace(self.path, bad)
            print(f"resource_lease: 예약 파일이 깨져 {bad.name}(으)로 옮기고 빈 목록으로 시작함 ({exc})", file=sys.stderr)
            return {"version": 1, "leases": []}

    def _save(self, data: dict) -> None:
        tmp = self.path.with_name(self.path.name + ".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        for attempt in range(40):               # Windows: a virus scanner may hold the file for a moment
            try:
                os.replace(tmp, self.path)
                return
            except PermissionError:
                if attempt == 39:
                    raise
                time.sleep(0.05)

    def _append_log(self, log: list) -> None:
        if not log:
            return
        try:
            if self.log_path.exists() and self.log_path.stat().st_size > LOG_MAX_BYTES:
                os.replace(self.log_path, self.log_path.with_suffix(".old"))
            with open(self.log_path, "a", encoding="utf-8") as fh:
                for event, lease in log:
                    row = {"t": datetime.now().astimezone().isoformat(timespec="seconds"), "event": event,
                           "id": lease["id"], "name": lease["name"], "gpu": lease["gpu"], "cpu": lease["cpu"],
                           "pids": [h["pid"] for h in lease["holders"]]}
                    if event in END_EVENTS:     # what ``history`` needs once the lease is gone
                        row.update({k: lease[k] for k in ("kind", "started_at", "exit", "cwd", "command", "resume")
                                    if lease.get(k) is not None})
                    fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        except OSError:
            pass                                # the log is for people; the lease file is what counts

    @staticmethod
    def _prune(data: dict, log: list) -> None:
        now, keep = time.time(), []
        for lease in data["leases"]:
            if lease["holders"]:
                ended = None if any(holder_alive(h) for h in lease["holders"]) else "ended"
            else:
                ended = "expired" if now >= (lease.get("expires") or 0) else None
            if ended:
                log.append((ended if lease["state"] == "held" else "gave up waiting", lease))
            else:
                keep.append(lease)
        data["leases"] = keep

    # -- policy ----------------------------------------------------------------------------------------------------
    def _request(self, name: str, cpu: int, gpu: bool, expect_s: Optional[float], pids: Optional[Sequence[int]],
                 command: Optional[str], ollama: Optional[str] = None, extra: Optional[dict] = None) -> Request:
        name = str(name or "").strip()
        if not 1 <= len(name) <= 80:
            raise ValueError("이름은 1~80자")
        if isinstance(cpu, bool) or not isinstance(cpu, int) or not 0 <= cpu <= self.policy.cpu_budget:
            raise ValueError(f"CPU 스레드는 0~{self.policy.cpu_budget}(예산) 사이의 정수, 받은 값 {cpu!r}")
        if not cpu and not gpu:
            raise ValueError("예약할 것이 없음: CPU 스레드가 0이고 GPU도 아님")
        if expect_s is not None and not expect_s > 0:
            raise ValueError("예상 시간은 0보다 커야 함")
        pids = [os.getpid()] if pids is None else [int(p) for p in pids]
        if not pids and expect_s is None:
            raise ValueError("보유 프로세스(pid)가 없는 예약에는 예상 시간이 있어야 함(그때 풀림)")
        if ollama and not gpu:
            raise ValueError("Ollama 예약은 GPU 예약이어야 함(--gpu)")
        return Request(name, cpu, bool(gpu), pids, expect_s, command, ollama or None, extra)

    def _blockers(self, leases: List[dict], req: Request, me: Optional[str]) -> List[str]:
        """Why ``req`` cannot start now; empty if it can.  Requests that waited longer reserve what they asked for."""
        held = [x for x in leases if x["state"] == "held"]
        ahead: List[dict] = []
        for x in leases:
            if x["id"] == me:
                break
            if x["state"] == "waiting":
                ahead.append(x)
        budget = self.policy.cpu_budget
        gpu_free = GPU_SLOTS - sum(1 for x in held if x["gpu"])
        cpu_free = budget - sum(x["cpu"] for x in held)
        out = []
        if req.gpu and gpu_free < 1:
            out += [f"GPU 사용 중: {describe(x)}" for x in held if x["gpu"]]
        if req.cpu > cpu_free:
            out.append(f"CPU {budget - cpu_free}/{budget} 예약됨: " + ", ".join(describe(x) for x in held if x["cpu"]))
        if not out:
            if req.gpu and gpu_free - sum(1 for x in ahead if x["gpu"]) < 1:
                out += [f"먼저 기다리는 GPU 요청: {describe(x)}" for x in ahead if x["gpu"]]
            if req.cpu > cpu_free - sum(x["cpu"] for x in ahead):
                out += [f"먼저 기다리는 CPU 요청: {describe(x)}" for x in ahead if x["cpu"]]
        return out

    def _record(self, leases: List[dict], req: Request, state: str) -> dict:
        while True:
            lid = f"{datetime.now():%m%d-%H%M%S}-{os.urandom(2).hex()}"
            if all(x["id"] != lid for x in leases):
                break
        now = time.time()
        return {"id": lid, "name": req.name, "state": state, "gpu": req.gpu, "cpu": req.cpu,
                "holders": [holder(os.getpid())], "queued_at": now, "started_at": None, "expect_s": req.expect_s,
                "expires": None, "command": req.command, "cwd": os.getcwd(), "ollama": req.ollama, **(req.extra or {})}

    @staticmethod
    def _grant(rec: dict, req: Request) -> None:
        now = time.time()
        rec.update(state="held", started_at=now, holders=[holder(p) for p in req.pids],
                   expires=None if req.pids else now + float(req.expect_s or 0))

    # -- API -------------------------------------------------------------------------------------------------------
    def acquire(self, name: str, cpu: int = 1, gpu: bool = False, *, expect_s: Optional[float] = None,
                pids: Optional[Sequence[int]] = None, wait: bool = True, timeout_s: Optional[float] = None,
                poll_s: Optional[float] = None, command: Optional[str] = None,
                on_wait: Optional[Callable[[List[str]], None]] = None, ollama: Optional[str] = None,
                extra: Optional[dict] = None) -> dict:
        """Take a lease, waiting in the queue unless ``wait`` is false.

        ``pids`` are the processes that keep the lease (default: this one).  An empty list makes a lease that ends
        ``expect_s`` seconds after it starts.  ``ollama`` (a server URL, GPU leases only) marks the lease as covering
        that Ollama server's runner.  ``extra`` is stored with the lease (``watch``, ``stall_s``, ``resume``, ``kind``).
        Raises ``LeaseBusy`` (no wait) or ``LeaseTimeout``.
        """
        req = self._request(name, cpu, gpu, expect_s, pids, command, ollama, extra)
        poll = self.policy.poll_s if poll_s is None else poll_s
        end = None if timeout_s is None else time.monotonic() + timeout_s
        me: Optional[str] = None                    # id of our waiting entry
        try:
            while True:
                with self._locked() as (data, log):
                    leases = data["leases"]
                    mine = next((x for x in leases if x["id"] == me), None)
                    blockers = self._blockers(leases, req, me if mine else None)
                    if not blockers:
                        if mine is None:
                            mine = self._record(leases, req, "held")
                            leases.append(mine)
                        self._grant(mine, req)
                        log.append(("granted", mine))
                        me = None
                        return dict(mine)
                    if wait and mine is None:       # first try, or our entry was lost: join the end of the queue
                        mine = self._record(leases, req, "waiting")
                        leases.append(mine)
                        me = mine["id"]
                        log.append(("waiting", mine))
                if not wait:
                    raise LeaseBusy(blockers)
                if end is not None and time.monotonic() >= end:
                    raise LeaseTimeout(blockers)
                if on_wait:
                    on_wait(blockers)
                time.sleep(poll if end is None else max(0.0, min(poll, end - time.monotonic())))
        finally:
            if me is not None:
                self._remove(me, "stopped waiting")

    def _remove(self, lease_id: str, event: str, exit_code: Optional[int] = None) -> bool:
        with self._locked() as (data, log):
            gone = [x for x in data["leases"] if x["id"] == lease_id]
            if exit_code is not None:
                gone = [{**x, "exit": exit_code} for x in gone]
            data["leases"] = [x for x in data["leases"] if x["id"] != lease_id]
            log += [(event, x) for x in gone]
        return bool(gone)

    def release(self, lease_id: str, exit_code: Optional[int] = None) -> bool:
        """End a lease (or a waiting request).  False if it is not there (already ended).

        ``exit_code`` is how the job ended, for ``history``."""
        return self._remove(lease_id, "released", exit_code)

    def history(self) -> List[dict]:
        """Leases that ended, oldest first, from the log (and the previous log file when it was rotated)."""
        rows = []
        for path in (self.log_path.with_suffix(".old"), self.log_path):
            try:
                lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
            except OSError:
                continue
            for line in lines:
                try:
                    row = json.loads(line)
                except ValueError:
                    continue                    # a line cut off by a crash
                if isinstance(row, dict) and row.get("event") in END_EVENTS:
                    rows.append(row)
        return rows

    def attach(self, lease_id: str, pid: int, replace: bool = False) -> bool:
        """Add a process that keeps the lease alive; with ``replace`` it becomes the only one."""
        with self._locked() as (data, log):
            lease = next((x for x in data["leases"] if x["id"] == lease_id and x["state"] == "held"), None)
            if lease is None:
                return False
            h = holder(pid)
            lease["holders"] = [h] if replace else [x for x in lease["holders"] if x["pid"] != h["pid"]] + [h]
            lease["expires"] = None
            log.append(("attached", lease))
        return True

    def get(self, lease_id: str) -> Optional[dict]:
        with self._locked() as (data, _log):
            return next((dict(x) for x in data["leases"] if x["id"] == lease_id), None)

    def snapshot(self) -> dict:
        with self._locked() as (data, _log):
            leases = [dict(x) for x in data["leases"]]
        held = [x for x in leases if x["state"] == "held"]
        return {"file": str(self.path), "cpu_threads": self.policy.cpu_threads, "cpu_budget": self.policy.cpu_budget,
                "gpu_slots": GPU_SLOTS, "cpu_used": sum(x["cpu"] for x in held), "gpu_used": sum(1 for x in held if x["gpu"]),
                "held": held, "waiting": [x for x in leases if x["state"] == "waiting"], "now": time.time()}


# -- GPU work outside leases ---------------------------------------------------------------------------------------

_NT = None
_ENTRY = None


def parse_gpu_processes(xml_text) -> Optional[List[dict]]:
    """``[{"pid", "type", "name"}]`` from ``nvidia-smi -q -x``; None if it is not that XML.

    ``type`` is "C" (compute only, e.g. CUDA), "G" (graphics) or "C+G".  On Windows (WDDM) every desktop app with a
    window shows up as "C+G"; a CUDA program without a window is "C"."""
    import xml.etree.ElementTree as ET
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return None
    procs, seen = [], set()
    for p in root.iter("process_info"):
        try:
            pid = int((p.findtext("pid") or "").strip())
        except ValueError:
            continue
        if pid not in seen:                         # one row per process, even with several GPUs
            seen.add(pid)
            procs.append({"pid": pid, "type": (p.findtext("type") or "").strip(),
                          "name": (p.findtext("process_name") or "").strip()})
    return procs


def gpu_processes(timeout_s: float = 15.0) -> Optional[List[dict]]:
    """Processes with a context on an NVIDIA GPU; None when nvidia-smi is missing or fails."""
    exe = shutil.which("nvidia-smi")
    if not exe:
        return None
    try:
        out = subprocess.run([exe, "-q", "-x"], capture_output=True, timeout=timeout_s, check=True).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    return parse_gpu_processes(out)


def parent_pids() -> Dict[int, int]:
    """Parent pid of every running process; empty when the processes cannot be listed."""
    if os.name != "nt":
        out = {}
        for d in Path("/proc").glob("[0-9]*"):
            try:
                out[int(d.name)] = int((d / "stat").read_text().rsplit(")", 1)[1].split()[1])
            except (OSError, ValueError, IndexError):
                pass
        return out
    import ctypes
    from ctypes import wintypes
    global _ENTRY
    k = _kernel32()
    if _ENTRY is None:
        class Entry(ctypes.Structure):              # PROCESSENTRY32W
            _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                        ("th32DefaultHeapID", ctypes.c_void_p), ("th32ModuleID", wintypes.DWORD),
                        ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                        ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD),
                        ("szExeFile", ctypes.c_wchar * 260)]
        k.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
        k.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
        for f in (k.Process32FirstW, k.Process32NextW):
            f.argtypes, f.restype = [wintypes.HANDLE, ctypes.POINTER(Entry)], wintypes.BOOL
        _ENTRY = Entry
    snap = k.CreateToolhelp32Snapshot(0x2, 0)       # TH32CS_SNAPPROCESS
    if not snap or snap == ctypes.c_void_p(-1).value:
        return {}
    try:
        entry = _ENTRY()
        entry.dwSize = ctypes.sizeof(_ENTRY)
        out = {}
        ok = k.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            out[int(entry.th32ProcessID)] = int(entry.th32ParentProcessID)
            ok = k.Process32NextW(snap, ctypes.byref(entry))
        return out
    finally:
        k.CloseHandle(snap)


def command_line(pid: int) -> Optional[str]:
    """Command line of a running process, or None when it cannot be read."""
    if os.name != "nt":
        try:
            return " ".join(Path(f"/proc/{pid}/cmdline").read_bytes().decode(errors="replace").split("\0")).strip() or None
        except OSError:
            return None
    import ctypes
    from ctypes import wintypes
    global _NT
    if _NT is None:
        nt = ctypes.WinDLL("ntdll")
        nt.NtQueryInformationProcess.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.ULONG,
                                                 ctypes.POINTER(wintypes.ULONG)]
        nt.NtQueryInformationProcess.restype = ctypes.c_long
        _NT = nt
    k = _kernel32()
    h = k.OpenProcess(0x1000, False, pid)           # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return None
    try:
        size = wintypes.ULONG(0)
        _NT.NtQueryInformationProcess(h, 60, None, 0, ctypes.byref(size))      # ProcessCommandLineInformation: size
        if not size.value:
            return None
        buf = ctypes.create_string_buffer(size.value)
        if _NT.NtQueryInformationProcess(h, 60, buf, size.value, ctypes.byref(size)) != 0:
            return None
        length = ctypes.c_ushort.from_buffer(buf).value                         # UNICODE_STRING: Length (bytes),
        ptr = ctypes.c_void_p.from_buffer(buf, ctypes.sizeof(ctypes.c_void_p)).value   # then the Buffer pointer
        return ctypes.wstring_at(ptr, length // 2) if ptr and length else None
    finally:
        k.CloseHandle(h)


def gpu_outside_leases(held: List[dict], procs: List[dict], parents: Dict[int, int],
                       created: Callable[[int], Optional[float]] = process_created,
                       command: Callable[[int], Optional[str]] = command_line) -> List[dict]:
    """Compute-only ("C") GPU processes that no GPU lease covers.

    A process is covered when it, or a process it descends from, holds a GPU lease: ``run`` holds the lease with its
    own pid and the command's, and the command may start the real interpreter as a child (the venv ``python.exe``
    does).  A parent is followed only if it started before its child, so a pid that Windows gave to a later process
    does not count.  A process under a lease without the GPU is listed with that lease's id in ``lease``.
    While a GPU lease taken for Ollama is held, Ollama's own processes (its runner) count as covered by it."""
    ollama_lease = next((x for x in held if x.get("gpu") and x.get("ollama")), None)
    owner: Dict[int, dict] = {}
    for lease in held:
        for h in lease.get("holders", []):
            if h["pid"] not in owner or lease["gpu"]:
                owner[h["pid"]] = lease
    rows = []
    for p in procs:
        if p.get("type") != "C":
            continue
        started = created(p["pid"])
        if started is None:                         # ended since nvidia-smi looked
            continue
        pid, born, lease = p["pid"], started, None
        for _ in range(64):
            if pid in owner:
                if owner[pid]["gpu"]:
                    lease = owner[pid]
                    break
                lease = lease or owner[pid]         # a CPU lease; a GPU lease further up still covers it
            parent = parents.get(pid)
            if not parent or parent == pid:
                break
            parent_born = created(parent)
            if parent_born is None or (born and parent_born and parent_born > born + 1.0):
                break
            pid, born = parent, parent_born
        if lease is None or not lease["gpu"]:
            cmd = command(p["pid"])
            if ollama_lease is not None and is_ollama_process(p, cmd):
                continue
            rows.append({**p, "command": cmd, "started": started or None,
                         "lease": lease["id"] if lease else None})
    return rows


def gpu_check(held: List[dict]) -> Optional[List[dict]]:
    """CUDA work on this PC that no GPU lease covers; None when nvidia-smi cannot tell."""
    procs = gpu_processes()
    return None if procs is None else gpu_outside_leases(held, procs, parent_pids())


# -- jobs: checks before the start, signs of a stall, how they ended ---------------------------------------------------

def size_bytes(text: str) -> int:
    """Bytes from ``500MB``, ``20GB`` or ``1.5TB`` (powers of 1024)."""
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*([mgt])b?", str(text).strip().lower())
    if not m or not float(m.group(1)):
        raise argparse.ArgumentTypeError(f"크기 형식이 아님: {text!r} (예: 500MB, 20GB)")
    return int(float(m.group(1)) * 1024 ** {"m": 2, "g": 3, "t": 4}[m.group(2)])


def free_space_need(text: str) -> Tuple[str, int]:
    """``20GB`` (disk of the working folder) or ``D:/out=20GB`` (disk of that path)."""
    path, sep, size = str(text).rpartition("=")
    return (path if sep else ".", size_bytes(size))


def precheck(needs: Sequence[str], free: Sequence[Tuple[str, int]]) -> List[str]:
    """Why a job should not start: missing inputs and disks with too little room."""
    out = [f"없는 입력: {p}" for p in needs if not Path(p).exists()]
    for path, need in free:
        where = Path(path).absolute()
        while not where.exists() and where != where.parent:     # an output folder that is not made yet
            where = where.parent
        try:
            left = shutil.disk_usage(where).free
        except OSError as exc:
            out.append(f"디스크 여유를 확인하지 못함: {path} ({exc})")
            continue
        if left < need:
            out.append(f"디스크 여유 부족: {path}에 {left / 1024 ** 3:.1f} GB 남음, {need / 1024 ** 3:.1f} GB 필요")
    return out


def last_output(paths: Sequence[str]) -> Optional[float]:
    """Newest modification time of the watched files; for a folder, of the entries directly in it."""
    newest = None
    for path in paths:
        try:
            times = [os.stat(path).st_mtime]
            if os.path.isdir(path):
                with os.scandir(path) as entries:
                    times += [os.stat(e.path).st_mtime for e in entries]
        except OSError:
            continue
        newest = max([t for t in (newest, *times) if t is not None])
    return newest


def add_activity(held: List[dict], now: float) -> None:
    """For leases with ``watch``: ``idle_s`` (time without new output since the start) and ``stalled``."""
    for x in held:
        if x.get("watch"):
            x["idle_s"] = max(0.0, now - max(x["started_at"], last_output(x["watch"]) or 0.0))
            x["stalled"] = x["idle_s"] >= (x.get("stall_s") or STALL_S)


def outcome(row: dict) -> Tuple[str, bool]:
    """How a job ended, and whether someone should look at it."""
    code = row.get("exit")
    if code is not None:
        return ("정상 종료", False) if code == 0 else (f"종료 코드 {code}", True)
    if row["event"] == "ended" and row.get("kind") == "run":    # the wrapper died too: crash, kill, reboot
        return "끊김(결과 모름)", True
    return "예약 끝(결과 모름)", False


def format_history(rows: List[dict]) -> str:
    if not rows:
        return "해당하는 작업 없음"
    lines = []
    for x in rows:
        took = ""
        if x.get("started_at"):
            took = f"  {_hms(datetime.fromisoformat(x['t']).timestamp() - x['started_at'])}"
        what = "+".join((["GPU"] if x.get("gpu") else []) + ([f"CPU {x['cpu']}"] if x.get("cpu") else []))
        lines.append(f"{x['t'][5:16].replace('T', ' ')}  {x['name']}  [{x['id']}, {what}]{took}  {outcome(x)[0]}")
        if outcome(x)[1]:
            lines += [f"    폴더: {x['cwd']}"] if x.get("cwd") else []
            if x.get("resume"):
                lines.append(f"    이어서: {x['resume']}")
            elif x.get("command"):
                lines.append(f"    실행했던 명령(이어서 하는지는 확인 필요): {x['command']}")
    return "\n".join(lines)


# -- command line --------------------------------------------------------------------------------------------------

def duration(text: str) -> float:
    """Seconds from ``90``, ``90s``, ``30m``, ``2h``, ``1h30m`` or ``1.5h``."""
    s = str(text).strip().lower()
    parts = re.findall(r"(\d+(?:\.\d+)?)([hms]?)", s)
    if not parts or "".join(a + b for a, b in parts) != s:
        raise argparse.ArgumentTypeError(f"시간 형식이 아님: {text!r} (예: 90s, 30m, 2h, 1h30m)")
    total = sum(float(a) * {"h": 3600, "m": 60, "s": 1, "": 1}[b] for a, b in parts)
    if total <= 0:
        raise argparse.ArgumentTypeError("시간은 0보다 커야 함")
    return total


def _hms(seconds: Optional[float]) -> str:
    if seconds is None:
        return "-"
    s = int(max(0, seconds))
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}"


def _default_name(cmd: List[str]) -> str:
    for i, arg in enumerate(cmd):
        if arg == "-m" and i + 1 < len(cmd):
            return cmd[i + 1]
        if arg.lower().endswith(".py"):
            return Path(arg).name
    return Path(cmd[0]).name


def _say(text: str) -> None:
    print(f"[resource_lease] {text}", file=sys.stderr, flush=True)


def _wait_printer() -> Callable[[List[str]], None]:
    """Says why a request waits, once per change of reason."""
    shown: List[str] = []

    def on_wait(blockers: List[str]) -> None:
        if blockers != shown:
            shown[:] = blockers
            _say("기다림: " + "; ".join(blockers))
    return on_wait


def _pad(text: str, width: int, right: bool = False) -> str:
    """Pad to a terminal width; Hangul and other wide characters take two columns."""
    import unicodedata
    text = str(text)
    while sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in text) > width:
        text = text[:-1]
    fill = " " * (width - sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in text))
    return fill + text if right else text + fill


def format_status(snap: dict) -> str:
    now = snap["now"]
    cols = ((17, False), (24, False), (4, False), (4, True), (15, False), (12, False), (9, True), (9, True))
    lines = ([f"설정 파일: {snap['config']}"] if snap.get("config") else []) + [f"예약 파일: {snap['file']}",
             f"CPU {snap['cpu_used']}/{snap['cpu_budget']} 스레드 예약됨 (PC 전체 {snap['cpu_threads']}), "
             f"GPU {snap['gpu_used']}/{snap['gpu_slots']} 예약됨"]

    def row(*cells: str) -> str:
        return " ".join(_pad(c, w, r) for c, (w, r) in zip(cells, cols)).rstrip()

    head = row("ID", "이름", "GPU", "CPU", " PID", "시작", "경과", "예상")
    for title, rows, since in (("예약", snap["held"], "started_at"), ("기다리는 요청", snap["waiting"], "queued_at")):
        lines += ["", f"{title}: {len(rows) if rows else '없음'}"]
        if rows:
            lines.append(head)
        for x in rows:
            elapsed = now - x[since]
            over = " 넘음" if x["state"] == "held" and x.get("expect_s") and elapsed > x["expect_s"] else ""
            pids = ",".join(str(h["pid"]) for h in x["holders"]) or "시간 예약"
            lines.append(row(x["id"], x["name"], "예" if x["gpu"] else "", str(x["cpu"]), " " + pids,
                             f"{datetime.fromtimestamp(x[since]):%m-%d %H:%M}", _hms(elapsed), _hms(x.get("expect_s"))) + over)
            if x.get("idle_s") is not None:
                mark = " → 멈춤 의심(끄지 말고 로그부터 확인)" if x.get("stalled") else ""
                lines.append(f"    마지막 새 출력 {_hms(x['idle_s'])} 전 (기준 {_hms(x.get('stall_s') or STALL_S)}){mark}")
    if "gpu_outside" in snap:
        lines += [""] + _format_gpu_outside(snap["gpu_outside"], now)
    return "\n".join(lines)


def _short_command(cmd: Optional[str], name: str, limit: int = 100) -> str:
    """The command with its program reduced to the file name, e.g. ``python.exe scripts/x.py --workers 4``."""
    m = re.match(r'\s*("[^"]*"|\S+)(.*)', cmd or "")
    text = (Path(m.group(1).strip('"')).name + m.group(2)) if m else Path(name).name or "?"
    return text if len(text) <= limit else text[:limit - 1] + "…"


def _format_gpu_outside(rows: Optional[List[dict]], now: float) -> List[str]:
    title = "예약 밖 GPU 작업 (GPU 예약 없이 도는 CUDA 프로세스)"
    if rows is None:
        return [f"{title}: 확인 못 함 (nvidia-smi 없음 또는 실패)"]
    lines = [f"{title}: {len(rows) if rows else '없음'}"]
    cols = ((7, True), (12, False), (9, True), (30, False))

    def row(*cells: str) -> str:
        return " ".join([_pad(c, w, r) for c, (w, r) in zip(cells, cols)] + [cells[-1]]).rstrip()

    if rows:
        lines.append(row("PID", "시작", "경과", "예약", "명령"))
    for x in rows:
        started = x.get("started")
        lines.append(row(str(x["pid"]), f"{datetime.fromtimestamp(started):%m-%d %H:%M}" if started else "-",
                         _hms(now - started) if started else "-",
                         f"{x['lease']}에 GPU 없음" if x.get("lease") else "없음",
                         _short_command(x.get("command"), x.get("name", ""))))
    return lines


def _unload_for(lease: Optional[dict]) -> None:
    """Before an Ollama GPU lease ends: empty the VRAM, so that the next holder gets the whole GPU."""
    if not lease or not lease.get("gpu") or not lease.get("ollama"):
        return
    try:
        names = unload_ollama(lease["ollama"])
        if names:
            _say(f"Ollama 모델을 내림: {', '.join(names)}")
    except TimeoutError as exc:
        _say(f"경고: {exc}")
    except OSError as exc:                          # server not running: nothing of ours is in VRAM through it
        _say(f"Ollama({lease['ollama']})에 닿지 않아 모델 내리기를 건너뜀: {exc}")


def _run(book: LeaseBook, a: argparse.Namespace) -> int:
    cmd = list(a.command[1:] if a.command[:1] == ["--"] else a.command)
    if not cmd:
        _say("실행할 명령이 없음: run [옵션] -- <명령>")
        return 2
    exe = shutil.which(cmd[0])                      # CreateProcess does not find ".venv/Scripts/python.exe" by itself
    if exe:
        cmd[0] = os.path.abspath(exe)
    problems = precheck(a.need, a.need_free)
    if problems:
        _say("시작하지 않음: " + "; ".join(problems))
        return PRECHECK_EXIT
    parent = os.environ.get(ENV_ID)
    if parent and book.get(parent):
        _say(f"이미 예약 {parent} 안에서 실행 중이라 새로 예약하지 않음")
        return subprocess.call(cmd)
    try:
        lease = book.acquire(a.name or _default_name(cmd), a.cpu, a.gpu, expect_s=a.expect, pids=[os.getpid()],
                             wait=not a.no_wait, timeout_s=a.timeout, command=subprocess.list2cmdline(cmd),
                             on_wait=_wait_printer(), ollama=a.ollama,
                             extra={"kind": "run", "watch": [os.path.abspath(p) for p in a.watch],
                                    "stall_s": a.stall, "resume": a.resume})
    except LeaseBusy as exc:
        _say(("기다리다 시간 초과: " if isinstance(exc, LeaseTimeout) else "예약하지 못함: ") + str(exc))
        return BUSY_EXIT
    except KeyboardInterrupt:
        return 130
    code: Optional[int] = None
    try:
        problems = precheck(a.need, a.need_free)    # the wait may have been long
        if problems:
            _say("시작하지 않음: " + "; ".join(problems))
            code = PRECHECK_EXIT
            return code
        _say(f"예약 {describe(lease)}")
        env = {**os.environ, ENV_FILE: str(book.path), ENV_ID: lease["id"], ENV_CPU: str(lease["cpu"]),
               ENV_GPU: "1" if lease["gpu"] else "0"}
        try:
            proc = subprocess.Popen(cmd, env=env)
        except OSError as exc:
            _say(f"명령을 시작하지 못함: {exc}")
            code = 127
            return code
        try:
            book.attach(lease["id"], proc.pid)      # the lease outlives this wrapper while the command runs
        except (LeaseError, OSError) as exc:
            _say(f"명령 pid를 예약에 붙이지 못함: {exc}")
        while True:
            try:
                code = proc.wait()
                return code
            except KeyboardInterrupt:               # the command got the same Ctrl+C; its exit decides
                _say("중단 신호를 받음. 명령이 끝나기를 기다림")
    finally:
        _unload_for(lease)
        try:
            book.release(lease["id"], code)
        except (LeaseError, OSError) as exc:       # the command's exit code matters more; the lease ends with us
            _say(f"예약 {lease['id']}을(를) 풀지 못함: {exc}")


def main(argv: Optional[Sequence[str]] = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")      # Korean Windows defaults to cp949
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(prog="resource_lease.py", description="이 PC의 GPU·CPU 스레드를 세션끼리 나눠 쓰는 예약")
    ap.add_argument("--file", type=Path, help="예약 파일 (기본: RESOURCE_LEASE_FILE, 없으면 설정의 lease_file)")
    ap.add_argument("--config", type=Path,
                    help=f"설정 파일 (기본: {ENV_CONFIG}, 없으면 작업 폴더 위쪽이나 ai_skills 옆의 {CONFIG_NAME})")
    sub = ap.add_subparsers(dest="cmd", required=True)
    st = sub.add_parser("status", help="지금 예약, 기다리는 요청, 예약 밖 GPU 작업")
    st.add_argument("--json", action="store_true")
    st.add_argument("--no-gpu-check", action="store_true", help="nvidia-smi로 예약 밖 GPU 작업을 찾지 않음")

    def request(p: argparse.ArgumentParser, name_required: bool) -> None:
        p.add_argument("--name", required=name_required, help="예약 이름 (run은 기본: 스크립트 이름)")
        p.add_argument("--gpu", action="store_true", help="GPU를 혼자 씀")
        p.add_argument("--cpu", type=int, default=1, help="CPU 스레드 수 (기본 1). --workers/--threads를 이 값에 맞춤")
        p.add_argument("--expect", type=duration, help="예상 시간 (예: 45m, 3h)")
        p.add_argument("--no-wait", action="store_true", help=f"바로 안 되면 기다리지 않고 끝냄 (종료 코드 {BUSY_EXIT})")
        p.add_argument("--timeout", type=duration, help=f"이만큼 기다려도 안 되면 끝냄 (종료 코드 {BUSY_EXIT})")
        p.add_argument("--ollama", nargs="?", const="", default=None, metavar="URL",
                       help="Ollama 클라이언트용 GPU 예약: 예약 중 Ollama 실행기를 이 예약 것으로 보고, 끝날 때 모델을 모두 "
                            "내린 뒤 푼다 (URL 기본: 설정의 [ollama] url)")

    run = sub.add_parser("run", help="예약 → 명령 실행 → 끝나면 해제. 종료 코드는 명령의 것")
    request(run, False)
    run.add_argument("--watch", action="append", default=[], metavar="PATH",
                     help="작업이 쓰는 로그 파일이나 출력 폴더 (여러 번 가능). status가 새 출력이 없는 시간을 보여 줌")
    run.add_argument("--stall", type=duration, help="--watch에 이만큼 새 출력이 없으면 멈춤 의심 (기본 15m)")
    run.add_argument("--resume", metavar="COMMAND", help="끊겼을 때 이어서 하는 명령. 기록만 하고 실행하지 않음")
    run.add_argument("--need", action="append", default=[], metavar="PATH",
                     help=f"있어야 하는 입력 (여러 번 가능). 없으면 시작하지 않음 (종료 코드 {PRECHECK_EXIT})")
    run.add_argument("--need-free", action="append", default=[], type=free_space_need, metavar="[PATH=]SIZE",
                     help=f"필요한 디스크 여유 (예: 20GB, D:/out=20GB). 모자라면 시작하지 않음 (종료 코드 {PRECHECK_EXIT})")
    run.add_argument("command", nargs=argparse.REMAINDER, help="-- 뒤에 실행할 명령")
    acq = sub.add_parser("acquire", help="예약만 함. 예약 ID를 출력")
    request(acq, True)
    acq.add_argument("--pid", type=int, action="append", default=[],
                     help="이 프로세스가 살아 있는 동안 예약 유지 (여러 번 가능). 없으면 --expect 뒤에 풀림")
    rel = sub.add_parser("release", help="예약 해제")
    rel.add_argument("ids", nargs="+")
    his = sub.add_parser("history", help="끝난 작업과 결과, 이어서 하는 명령")
    his.add_argument("--failed", action="store_true", help="실패했거나 끊긴 작업만")
    his.add_argument("--limit", type=int, default=10, help="최근 몇 개 (기본 10)")
    his.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    try:
        settings = load_settings(a.config)
        book = LeaseBook(a.file or settings["lease_file"], settings["policy"])
        if getattr(a, "ollama", None) is not None:
            a.ollama = (a.ollama or settings["ollama_url"]).rstrip("/")
        if a.cmd == "status":
            snap = book.snapshot()
            snap["config"] = str(settings["config"]) if settings["config"] else None
            add_activity(snap["held"], snap["now"])
            if not a.no_gpu_check:
                snap["gpu_outside"] = gpu_check(snap["held"])
            print(json.dumps(snap, ensure_ascii=False, indent=1) if a.json else format_status(snap))
            return 0
        if a.cmd == "history":
            book.snapshot()                         # writes jobs that died since the last look into the log first
            rows = [x for x in book.history() if not a.failed or outcome(x)[1]][-max(1, a.limit):]
            print(json.dumps(rows, ensure_ascii=False, indent=1) if a.json else format_history(rows))
            return 0
        if a.cmd == "release":
            for i in a.ids:
                _unload_for(book.get(i))
            missing = [i for i in a.ids if not book.release(i)]
            for i in missing:
                _say(f"없는 예약(이미 끝남): {i}")
            return 1 if missing else 0
        if a.cmd == "run":
            return _run(book, a)
        try:
            lease = book.acquire(a.name, a.cpu, a.gpu, expect_s=a.expect, pids=a.pid, wait=not a.no_wait,
                                 timeout_s=a.timeout, on_wait=_wait_printer(), ollama=a.ollama)
        except LeaseBusy as exc:
            _say(("기다리다 시간 초과: " if isinstance(exc, LeaseTimeout) else "예약하지 못함: ") + str(exc))
            return BUSY_EXIT
        print(lease["id"], flush=True)
        _say(f"예약 {describe(lease)}")
        return 0
    except ValueError as exc:
        _say(f"잘못된 요청: {exc}")
        return 2
    except (LeaseError, OSError) as exc:
        _say(f"예약 파일을 쓸 수 없음: {exc}")
        return 3


if __name__ == "__main__":
    sys.exit(main())
