# -*- coding: utf-8 -*-
"""office-drm-bridge 워커 (Windows, 사용자가 직접 기동한다).

bridge/inbox 의 요청 JSON 을 폴링해 doc-writer backend의 고정된 연산만 실행한다.
기본은 자동 실행이다(사용자가 채팅에서 제안을 수락한 뒤의 요청). --confirm 을 주면
요청마다 이 콘솔에서 y/N 을 묻는다.

    python bridge_worker.py [--root <저장소>] [--confirm] [--poll 2] [--retention-hours 24]
종료: Ctrl+C
"""
import argparse
import hashlib
import json
import os
import signal
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bridge_core as core  # noqa: E402

SKILLS = os.path.abspath(os.path.join(HERE, "..", ".."))
SCRIPTS = {
    "read": os.path.join(SKILLS, "doc-writer", "backends", "office-reader", "scripts", "read_office_doc.py"),
    "write": os.path.join(SKILLS, "doc-writer", "backends", "office-writer", "scripts", "write_office_doc.py"),
    "render": os.path.join(SKILLS, "doc-writer", "backends", "office-reader", "scripts", "render_office_doc.py"),
    "hwpx": os.path.join(SKILLS, "doc-writer", "backends", "hwp", "scripts", "hwpx_drm.py"),
}


def console_confirm(req, plan):
    print("\n--- 확인 요청 -----------------------------")
    print(" op      : %s" % plan["op"])
    print(" path    : %s" % req.get("path"))
    print(" 사유    : %s" % req.get("reason"))
    print(" 수락근거: %s" % req.get("plan_ref"))
    return input(" 실행할까요? [y/N] ").strip().lower() == "y"


def process_one(root, name, python, confirm, runner=core.default_runner, scripts=SCRIPTS, waiter=None):
    inbox = os.path.join(root, "bridge", "inbox")
    full = os.path.join(inbox, name)
    rid = name[:-5]
    with open(full, "rb") as f:
        raw = f.read(core.MAX_REQ_BYTES + 1)
    digest = hashlib.sha256(raw).hexdigest()
    done = os.path.join(root, "bridge", "done")
    outp = os.path.join(root, "bridge", "outbox", rid + ".json")
    if not core.ID_RE.match(rid):
        rid = "invalid_" + digest[:8]
        res = {"id": rid, "status": "rejected", "notes": ["파일명이 요청 id 형식이 아니다"]}
        outp = os.path.join(root, "bridge", "outbox", rid + ".json")
    elif os.path.exists(outp) or os.path.exists(os.path.join(done, rid + ".json")):
        res = {"id": rid, "status": "rejected", "notes": ["이미 처리된 id 다 (재사용 거부)"]}
        outp = os.path.join(root, "bridge", "outbox", rid + ".dup-%s.json" % digest[:6])
    else:
        res = core.handle_request(root, raw, rid, python, scripts, runner, confirm, waiter)
    core.write_json_atomic(outp, res)
    dest = os.path.join(done, rid + ".json")
    if os.path.exists(dest):
        dest = os.path.join(done, "%s.%s.json" % (rid, digest[:6]))
    os.replace(full, dest)
    core.audit(root, {"id": res.get("id"), "op": res.get("op"), "status": res["status"],
                      "exit_code": res.get("exit_code"), "req_sha256": digest,
                      "path": res.get("path"), "outputs": [o["path"] for o in res.get("outputs", [])]})
    return res


def heartbeat(root, seq, mode, state=None):
    hb = {"pid": os.getpid(), "seq": seq, "ts": time.time(), "mode": mode, "version": core.VERSION}
    if state:
        hb["state"] = state                  # 처리 중인 요청·한/글 닫기 기다림(P1-2) — 클라이언트가 기다리는 동안 보여 준다
    core.write_json_atomic(os.path.join(root, "bridge", "worker_alive.json"), hb)


class Beater(object):
    """처리 중에도 하트비트가 이어지게 별도 스레드로 갱신한다.
    (한/글·오피스 요청은 수 초~수십 초 걸리는데, 그동안 갱신이 멈추면 클라이언트가 워커를 꺼진 것으로 오판한다)"""
    def __init__(self, root, mode, interval=2.0):
        self.root, self.mode, self.interval = root, mode, interval
        self.seq = 0
        self.state = None
        self._stop = threading.Event()
        self._t = threading.Thread(target=self._run, name="bridge-heartbeat", daemon=True)

    def _run(self):
        while not self._stop.is_set():
            self.seq += 1
            try:
                heartbeat(self.root, self.seq, self.mode, self.state)
            except OSError:
                pass
            self._stop.wait(self.interval)

    def start(self):
        self.seq += 1
        heartbeat(self.root, self.seq, self.mode)       # 첫 요청 처리 전에 이미 살아 있음을 알린다
        self._t.start()

    def stop(self):
        self._stop.set()
        if self._t.is_alive():
            self._t.join(timeout=5)


def main(argv=None):
    ap = argparse.ArgumentParser(description="office-drm-bridge 워커")
    ap.add_argument("--root", help="작업 프로젝트(기본: AI_PROJECT_ROOT 또는 실행 프로젝트)")
    ap.add_argument("--confirm", action="store_true", help="요청마다 콘솔에서 y/N 을 묻는다")
    ap.add_argument("--poll", type=float, default=2.0)
    ap.add_argument("--retention-hours", type=float, default=24.0,
                    help="quarantine/work 의 평문 산출물 보존 시간(초과분 자동 삭제, 0=끔)")
    ap.add_argument("--once", action="store_true", help="대기 중인 요청만 처리하고 끝낸다(시험용)")
    ap.add_argument("--hwp-wait", type=float, default=core.HWP_WAIT_SEC,
                    help="한/글(Hwp.exe)이 켜져 있으면 닫히기를 기다리는 최대 초(기본 %d, 0=기다리지 않고 바로 실행)" % core.HWP_WAIT_SEC)
    opt = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(line_buffering=True, errors="replace")
    except Exception:
        pass
    # 콘솔 창을 닫거나 종료 신호를 받아도 하트비트를 지우고 끝낸다(클라이언트가 꺼진 것을 알게)
    for name in ("SIGTERM", "SIGBREAK"):
        if hasattr(signal, name):
            try:
                signal.signal(getattr(signal, name), lambda *a: sys.exit(0))
            except (ValueError, OSError):
                pass
    root = core.project_root(opt.root)
    core.ensure_dirs(root)
    mode = "confirm" if opt.confirm else "auto"
    print("office-drm-bridge 워커 v%s | root=%s | 모드=%s" % (core.VERSION, root, mode))
    if sys.platform == "win32":
        try:
            import win32com.client  # noqa: F401
        except ImportError:
            print("경고: pywin32 가 없다 — python -m pip install pywin32 (없으면 읽기/쓰기 요청이 실패한다)")
    for label, key in (("office-reader", "read"), ("office-render", "render"), ("office-writer", "write"), ("hwp", "hwpx")):
        ok = os.path.isfile(SCRIPTS[key])
        print("  백엔드 %-18s %s" % (label, "있음" if ok else "없음 — 해당 연산은 실패한다"))
    print("  hwpx-drm 지문: %s" % core.tree_sha(os.path.dirname(SCRIPTS["hwpx"])))
    for op, script in (("insert", core.INSERT_SCRIPT), ("figpack", core.FIGPACK_SCRIPT), ("write", core.WRITE_SCRIPT),
                       ("merge", core.MERGE_SCRIPT), ("front", core.FRONT_SCRIPT)):
        tool = os.path.join(core.SKILLS_DIR, *script)
        print("  백엔드 %-18s %s" % ("%s(doc-writer)" % op, ("있음 · 지문 %s" % core.tree_sha(os.path.dirname(tool)))
                                    if os.path.isfile(tool) else "없음 — %s 연산은 거절된다" % op))
    try:
        core.check_tool(root, core.WRITE_SCRIPT, "write")
        print("  작성 도구 지문(insert_pin.json): 같음")
    except core.Reject as e:
        print("  작성 도구 확인: %s" % e)
    sdd = os.path.join(core.SKILLS_DIR, *core.SDD_SCRIPT)
    if os.path.isfile(sdd):                                  # SDD 4·5장 그림(sdd-uml 스킬) — 설치돼 있을 때만
        try:
            core.check_tool(root, core.SDD_SCRIPT, "sdd")
            print("  백엔드 %-18s 있음 · 지문 같음" % "sdd(sdd-uml)")
        except core.Reject as e:
            print("  백엔드 %-18s %s" % ("sdd(sdd-uml)", e))
        bad = [k for k in core.SDD_ENV_BLOCK if os.environ.get(k)]
        if bad:
            print("  경고: %s 가 설정돼 있다 — sdd·icd 요청은 거절된다(팀 고정 그림이 아니다). 변수를 지우고 워커를 다시 켠다" % ", ".join(bad))
    icd = os.path.join(core.SKILLS_DIR, *core.ICD_SCRIPT)
    if os.path.isfile(icd):                                  # ICD 그림(icd-writer 스킬 — sdd-uml 엔진) — 설치돼 있을 때만
        try:
            core.check_tool(root, core.ICD_SCRIPT, "icd")
            print("  백엔드 %-18s 있음 · 지문 같음" % "icd(icd-writer)")
        except core.Reject as e:
            print("  백엔드 %-18s %s" % ("icd(icd-writer)", e))
    if opt.hwp_wait > 0:
        print("  한/글 요청은 Hwp.exe 가 켜져 있으면 닫힐 때까지 기다린다(최대 %d분) — 결과를 보려고 켠 한/글을 닫으면 이어서 실행한다"
              % (opt.hwp_wait // 60))
    else:
        print("  (--hwp-wait 0: 한/글 요청은 Hwp.exe 가 떠 있으면 종료코드 2 로 거부된다 — 한/글을 닫아 둔다)")
    print("종료: Ctrl+C\n")
    confirm = console_confirm if opt.confirm else None
    last_purge = 0.0
    beater = Beater(root, mode)

    def on_state(st):
        beater.state = st
        if st and st.get("state") == "hwp_wait":
            print("   .. 한/글(Hwp.exe)이 켜져 있다 — 닫히기를 기다린다(%s %s, 최대 %d분)"
                  % (st.get("op"), st.get("id"), st.get("max_wait", 0) // 60))
        elif st and st.get("state") == "running":
            print("   .. 한/글이 닫혔다 — 실행한다(%s %s)" % (st.get("op"), st.get("id")))
    waiter = core.HwpWaiter(max_wait=opt.hwp_wait, on_state=on_state)
    try:
        beater.start()
        while True:
            if opt.retention_hours > 0 and time.time() - last_purge > 600:
                gone = core.purge_old(root, opt.retention_hours)
                if gone:
                    print("보존기간 초과 평문 산출물 %d개 삭제" % len(gone))
                last_purge = time.time()
            inbox = os.path.join(root, "bridge", "inbox")
            names = sorted(n for n in os.listdir(inbox) if n.endswith(".json"))
            for i, name in enumerate(names):
                if i >= core.MAX_QUEUE:
                    break
                print("[%s] 요청 %s" % (time.strftime("%H:%M:%S"), name))
                try:
                    beater.state = {"id": name[:-5], "state": "running"}
                    res = process_one(root, name, sys.executable, confirm, waiter=waiter)
                    print("   -> %s (exit=%s)" % (res["status"], res.get("exit_code")))
                except Exception as e:
                    print("   -> 처리 중 오류: %s: %s" % (type(e).__name__, e))
                finally:
                    beater.state = None
            if opt.once:
                return 0
            time.sleep(opt.poll)
    except (KeyboardInterrupt, SystemExit):
        print("\n워커를 종료한다.")
        return 0
    finally:
        beater.stop()
        try:
            os.remove(os.path.join(root, "bridge", "worker_alive.json"))
        except OSError:
            pass


if __name__ == "__main__":
    sys.exit(main())
