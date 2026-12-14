"""HWP 세션 가짜 COM 시험. 설치 후 tools/doc-writer/backends/hwp/tests에서 발견한다."""
import sys
import tempfile
import time
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
sys.path.insert(0, str(HERE))
import hwp_session as hs          # noqa: E402
from fake_hwp import FakeHwp, FakeProcs, make_env, DECL16   # noqa: E402


def session(fake, **kw):
    d, p, k, st = make_env(fake, pids_before=kw.pop("pids_before", ()), new_pid=kw.pop("new_pid", 4242))
    return hs.HwpSession(dispatch=d, pids=p, killer=k, **kw), st


class TestSession(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.doc = self.tmp / "a.hwpx"
        self.doc.write_bytes(b"BMS DocuRay\x03\x01" + b"\x00" * 32)

    def test_running_hwp_blocks_start(self):                 # F-026
        s, _ = session(FakeHwp(), pids_before={111})
        with self.assertRaises(hs.PreconditionError) as cm:
            s.start()
        self.assertEqual(cm.exception.code, 2)

    def test_allow_running_ok(self):
        s, _ = session(FakeHwp(), pids_before={111}, allow_running=True)
        with s:
            self.assertEqual(s.pid, 4242)

    def test_pywin32_missing_is_code6(self):
        def boom():
            raise ImportError("No module named win32com")
        s = hs.HwpSession(dispatch=boom, pids=lambda: set())
        with self.assertRaises(hs.ComUnavailable) as cm:
            s.start()
        self.assertEqual(cm.exception.code, 6)

    def test_module_warning_and_version(self):               # U-12
        msgs = []
        s, _ = session(FakeHwp(module_ok=False), log=msgs.append)
        with s:
            self.assertFalse(s.module_ok)
            self.assertEqual(s.version, "13, 0, 0, 3903")
        self.assertTrue(any("보안승인 모듈" in m for m in msgs))

    def test_open_fallback_then_fail_code4(self):
        seen = []
        fake = FakeHwp(open_ok=lambda p, f, a: seen.append(a) or False)
        s, _ = session(fake)
        with s, self.assertRaises(hs.OpenFailed) as cm:
            s.open(self.doc)
        self.assertEqual(cm.exception.code, 4)
        self.assertEqual(seen, [hs.OPEN_ARG, ""])             # 옵션 인자 → 빈 인자 순서로 재시도

    def test_open_fallback_success(self):
        fake = FakeHwp(open_ok=lambda p, f, a: a == "")
        s, _ = session(fake)
        with s:
            s.open(self.doc)
            self.assertEqual(s.open_arg_used, "")

    def test_missing_file_code2(self):
        s, _ = session(FakeHwp())
        with s, self.assertRaises(hs.PreconditionError):
            s.open(self.tmp / "nope.hwpx")

    def test_export_hwpml_fixes_decl(self):                  # F-034 음성대조: 고치기 전엔 파서가 거부
        fake = FakeHwp()
        fake.texts = ["SYN_X"]
        s, _ = session(fake)
        with s:
            raw = fake.GetTextFile("HWPML2X", "")
            with self.assertRaises(ET.ParseError):
                ET.fromstring(raw.encode("utf-8"))
            x = s.export_hwpml()
        self.assertEqual(ET.fromstring(x.encode("utf-8")).tag, "HWPML")
        self.assertNotIn("UTF-16", x)

    def test_unsupported_export_refused(self):               # F-047
        fake = FakeHwp()
        s, _ = session(fake)
        with s:
            with self.assertRaises(ValueError):
                s.export("HWPX")
        self.assertNotIn(("GetTextFile", "HWPX"), fake.log)

    def test_timeout_kills_only_own_pid_code5(self):         # F-019
        fake = FakeHwp(slow_export=1.2)
        s, st = session(fake, timeout=1)
        with s:
            with self.assertRaises(hs.TimeoutKilled) as cm:
                s.export_hwpml()
            self.assertEqual(cm.exception.code, 5)
            with self.assertRaises(hs.TimeoutKilled):        # 이후 호출도 막힌다
                s.export_text()
        self.assertEqual(st["killed"], [4242])
        self.assertNotIn(("Quit",), fake.log)                # 죽은 프로세스에 Quit 를 부르지 않음

    def test_no_pid_disables_watchdog(self):
        msgs = []
        s, st = session(FakeHwp(slow_export=0.2), timeout=0.05, new_pid=None, log=msgs.append)
        with s:
            s.export_hwpml()                                 # 감시 꺼짐 → 시간초과 없이 끝남
        self.assertEqual(st["killed"], [])
        self.assertTrue(any("PID" in m for m in msgs))

    def test_close_discards_and_quits(self):
        fake = FakeHwp()
        s, _ = session(fake)
        with s:
            pass
        self.assertIn(("Clear", 1), fake.log)
        self.assertIn(("Quit",), fake.log)

    # ---- F-061: Quit 는 비동기 - 닫을 때 내 Hwp.exe 가 끝날 때까지 기다린다
    def _procs_session(self, procs, cls=None, **kw):
        fake = FakeHwp()
        d, p, k = procs.env(fake)
        return (cls or hs.HwpSession)(dispatch=d, pids=p, killer=k, sleep=lambda t: None, **kw)

    def test_close_waits_for_own_exit(self):
        procs = FakeProcs(linger=3)
        s = self._procs_session(procs)
        with s:
            pid = s.pid
        self.assertEqual(s.exit_state, "exited")
        self.assertNotIn(pid, procs.pids())
        self.assertEqual(procs.killed, [])

    def test_close_kills_own_pid_if_never_exits(self):
        msgs = []
        procs = FakeProcs(linger=None, preexisting={777})
        s = self._procs_session(procs, allow_running=True, log=msgs.append)
        with s:
            pid = s.pid
        self.assertEqual(s.exit_state, "killed")
        self.assertEqual(procs.killed, [pid])                # 남의 PID(777)는 건드리지 않는다
        self.assertIn(777, procs.pids())
        self.assertTrue(any("강제 종료" in m for m in msgs))

    def test_back_to_back_sessions(self):
        procs = FakeProcs(linger=3)
        with self._procs_session(procs):
            pass
        with self._procs_session(procs) as s2:               # 고친 동작: 바로 이어도 시작된다
            self.assertIsNotNone(s2.pid)

    def test_back_to_back_negative_control(self):           # 기다리지 않으면 현장 증상(번갈아 거부)이 재현된다
        class NoWait(hs.HwpSession):
            def _wait_exit(self):
                return "not_waited"
        procs = FakeProcs(linger=3)
        with self._procs_session(procs, cls=NoWait):
            pass
        with self.assertRaises(hs.PreconditionError):
            self._procs_session(procs, cls=NoWait).start()

    def test_attached_to_foreign_hwp_untouched(self):       # 검토 7: 새 PID 가 없으면 남의 한/글 - 손대지 않는다
        fake = FakeHwp()
        s, _ = session(fake, pids_before={111}, new_pid=None, allow_running=True)
        with self.assertRaises(hs.PreconditionError):
            s.start()
        s.close()
        self.assertNotIn(("Clear", 1), fake.log)
        self.assertNotIn(("Quit",), fake.log)
        self.assertEqual(s.exit_state, "foreign_untouched")

    def test_close_calls_under_watchdog(self):               # 검토 7: Clear·Quit 도 시간 제한 안에서
        s, _ = session(FakeHwp())
        with s:
            pass
        names = [c[0] for c in s.calls]
        for n in ("RegisterModule", "Version", "Clear", "Quit"):
            self.assertIn(n, names)

    # ---- F-062·F-063
    def test_run_is_void(self):
        s, _ = session(FakeHwp())
        with s:
            self.assertIsNone(s.run("TableMergeCell"))       # 반환값으로 성공을 판정하지 않는다

    def test_action_setitem_fallback(self):
        fake = FakeHwp()
        s, _ = session(fake)
        with s:
            ok = s.action("HeaderFooter", "HeaderFooter", HeaderFooterCtrlType=0, Type=0)
        self.assertTrue(ok)
        self.assertIn(("SetItem", "HeaderFooterCtrlType"), fake.log)
        self.assertNotIn(("SetItem", "Type"), fake.log)      # 대입되는 항목은 그대로 속성으로
        self.assertEqual(s.setitem_used, ["HeaderFooter.HeaderFooterCtrlType"])

    def test_action_setitem_negative_control(self):         # 대체 없이 속성 대입만 하면 실측 오류가 재현된다
        fake = FakeHwp()
        ps = fake.HParameterSet.HHeaderFooter
        with self.assertRaises(AttributeError):
            ps.HeaderFooterCtrlType = 0

    def test_fix_decl_variants(self):
        self.assertEqual(hs.fix_decl(""), "")
        self.assertTrue(hs.fix_decl("﻿" + DECL16 + "<A/>").startswith('<?xml version="1.0" encoding="UTF-8"?><A/>'))
        self.assertEqual(hs.fix_decl("﻿<A/>"), "<A/>")

    def test_head_kind(self):
        p = self.tmp / "h.bin"
        for data, kind in ((b"BMS DocuRay\x03", "DOCURAY"), (b"PK\x03\x04xx", "PLAIN_ZIP"),
                           (b"\xd0\xcf\x11\xe0xx", "PLAIN_OLE2"), (b"", "EMPTY")):
            p.write_bytes(data)
            self.assertEqual(hs.head_kind(p), kind)


class _Win:
    def __init__(self):
        self.Visible = True


class _Wins:
    def __init__(self):
        self.win = _Win()

    def Item(self, i):
        return self.win


class FocusHwp(FakeHwp):
    """창 숨김을 받는 가짜 한/글. 띄워지면 전경을 가져가고(실측), 숨기면 전경이 원래 창으로 돌아가지 않을 수 있다."""

    def __init__(self, focus, **kw):
        super().__init__(**kw)
        self.XHwpWindows = _Wins()
        self._f = focus


class FakeFocus:
    """전경 창 표. 창 이름(str)이 hwnd 대신이다. owner 는 창 -> PID."""

    def __init__(self, fg="editor"):
        self.fg, self.owner, self.restored = fg, {"hwp_main": 4242}, []

    def foreground(self):
        return self.fg

    def owner_pid(self, h):
        return self.owner.get(h)

    def owner_exe(self, h):
        return "Hwp.exe" if h in self.owner else "other.exe"

    def is_shell(self, h):
        return h in (None, "taskbar")

    def restore(self, h):
        self.restored.append(h)
        self.fg = h
        return True


class TestFocus(unittest.TestCase):
    """한/글이 사용자 타이핑 중인 창의 전경을 뺏지 않는다 (2026-11-28 실측: '빈 문서 1 - 한글' 이 전경을 가져갔다)."""

    def _session(self, focus, fake=None, steal=True, pids_before=(), new_pid=4242, **kw):
        fake = fake or FocusHwp(focus)
        d, p, k, st = make_env(fake, pids_before=pids_before, new_pid=new_pid)

        def dispatch():
            if steal:
                focus.fg = "hwp_main"
            return d()
        return hs.HwpSession(dispatch=dispatch, pids=p, killer=k, sleep=lambda t: None, focus=focus, **kw), fake

    def test_hides_window_and_gives_focus_back(self):
        f = FakeFocus()
        s, fake = self._session(f, hide=True)
        with s:
            self.assertFalse(fake.XHwpWindows.win.Visible)
            self.assertTrue(s.hidden)
            self.assertEqual(f.fg, "editor")
        self.assertEqual(f.restored, ["editor"])
        self.assertIn("HideWindow", [c[0] for c in s.calls])  # 시간 제한 감시 안에서

    def test_hidden_before_pid_lookup(self):                 # 실측: tasklist(약 0.4초)를 기다리면 그동안 전경을 뺏긴다
        f = FakeFocus()
        s, fake = self._session(f, hide=True)
        orig = s._pids
        seen = {}

        def pids():
            if s.hwp is not None:
                seen.setdefault("visible_at_lookup", fake.XHwpWindows.win.Visible)
                seen.setdefault("fg_at_lookup", f.fg)
            return orig()
        s._pids = pids
        with s:
            pass
        self.assertEqual(seen, {"visible_at_lookup": False, "fg_at_lookup": "editor"})

    def test_foreign_hwp_window_not_hidden(self):            # 사용자 한/글에 붙었으면 창을 숨기지 않는다
        f = FakeFocus()
        s, fake = self._session(f, hide=True, pids_before={111}, new_pid=None, allow_running=True)
        with self.assertRaises(hs.PreconditionError):
            s.start()
        self.assertTrue(fake.XHwpWindows.win.Visible)
        self.assertNotIn("HideWindow", [c[0] for c in s.calls])

    def _wait_fg(self, f, want, limit=2.0):
        t = time.time()
        while f.fg != want and time.time() - t < limit:
            time.sleep(0.005)
        return f.fg

    def test_guard_catches_steal_during_dispatch(self):      # 실측: Dispatch 가 끝나기 약 0.3초 전에 전경을 가져간다
        f = FakeFocus()
        caught = {}
        s, fake = self._session(f, hide=True, guard=True, steal=False)
        orig = s._dispatch

        def slow_dispatch():
            f.fg = "hwp_main"                                 # 생성 도중 전경을 가져간다
            caught["fg"] = self._wait_fg(f, "editor")         # Dispatch 가 끝나기 전에 감시 스레드가 되돌린다
            return orig()
        s._dispatch = slow_dispatch
        with s:
            self.assertIsNotNone(s._guard_thread)
            f.fg = "hwp_main"                                 # 세션 중 잠깐 올라와도
            self.assertEqual(self._wait_fg(f, "editor"), "editor")
        self.assertEqual(caught["fg"], "editor")
        self.assertIsNone(s._guard_thread)                    # 닫으면 감시를 멈춘다

    def test_guard_stops_when_start_fails(self):
        f = FakeFocus()
        s, _ = self._session(f, hide=True, guard=True, pids_before={111}, new_pid=None, allow_running=True)
        with self.assertRaises(hs.PreconditionError):
            s.start()
        self.assertIsNone(s._guard_thread)

    def test_call_that_raises_hwp_is_reverted(self):          # 실측: 닫기 무렵 한/글이 잠깐 전경으로 올라온다
        f = FakeFocus()
        s, _ = self._session(f, hide=True, steal=False)
        with s:
            s.call("Grab", lambda: setattr(f, "fg", "hwp_main"))
            self.assertEqual(f.fg, "editor")

    def test_restore_failure_warns_once(self):
        f, msgs = FakeFocus(), []
        f.restore = lambda h: False
        s, _ = self._session(f, hide=True, log=msgs.append)
        with s:
            pass
        self.assertEqual(sum("되돌리지 못했다" in m for m in msgs), 1)

    def test_user_switched_window_is_left_alone(self):
        f = FakeFocus()
        s, _ = self._session(f, hide=True)
        with s:
            f.fg = "browser"                                  # 사용자가 그새 다른 창을 골랐다
        self.assertEqual(f.restored, ["editor"])              # 시작 때 한 번만 - 닫을 때 browser 를 뺏지 않는다
        self.assertEqual(f.fg, "browser")

    def test_close_returns_focus_from_taskbar(self):
        f = FakeFocus()
        s, _ = self._session(f, hide=True, steal=False)
        with s:
            self.assertEqual(f.restored, [])                  # 뺏기지 않았으면 손대지 않는다
            f.fg = "taskbar"                                  # 한/글이 끝나며 전경을 작업 표시줄에 떨궜다
        self.assertEqual(f.restored, ["editor"])

    def test_hide_failure_warns_and_continues(self):
        f, msgs = FakeFocus(), []
        s, _ = self._session(f, fake=FakeHwp(), hide=True, log=msgs.append)   # XHwpWindows 가 없다
        with s:
            self.assertFalse(s.hidden)
            self.assertEqual(f.fg, "editor")                  # 숨기지 못해도 전경은 되돌린다
        self.assertTrue(any("숨기지 못했다" in m for m in msgs))

    def test_injected_dispatch_defaults_off(self):            # 가짜 COM 시험은 실제 창을 건드리지 않는다
        s, _ = session(FakeHwp())
        self.assertFalse(s.hide)
        self.assertIsNone(s._focus)
        with s:
            pass
        self.assertNotIn("HideWindow", [c[0] for c in s.calls])

    def test_real_default_and_env_off(self):
        self.assertTrue(hs.HwpSession().hide)
        self.assertIsInstance(hs.HwpSession()._focus, hs.WinFocus)
        old = hs.os.environ.get("DOC_WRITER_HWP_VISIBLE")
        hs.os.environ["DOC_WRITER_HWP_VISIBLE"] = "1"
        try:
            self.assertFalse(hs.HwpSession().hide)
        finally:
            if old is None:
                del hs.os.environ["DOC_WRITER_HWP_VISIBLE"]
            else:
                hs.os.environ["DOC_WRITER_HWP_VISIBLE"] = old


if __name__ == "__main__":
    unittest.main()
