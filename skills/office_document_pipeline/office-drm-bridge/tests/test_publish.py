# -*- coding: utf-8 -*-
"""P1-2 시험: publish(write → front → (search → replace) → pdf 한 요청)·새 판 이름·한/글이 켜져 있으면 기다림.

    python -m pytest .claude/skills/office-drm-bridge/tests/test_publish.py -q

한/글·COM 없이 가짜 실행기와 가짜 Hwp.exe 조회로 완결한다.
"""
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
sys.path.insert(0, HERE)
import bridge_core as core      # noqa: E402
import bridge_worker as worker  # noqa: E402
import bridge_client as client  # noqa: E402
from test_bridge import req, raw  # noqa: E402
from test_bridge_hwpx import (InsertBase, FakeWrite, FakeFront, FakeHwpx, WRITE_SPEC, PY, RID)  # noqa: E402


class FakeAll:
    """publish 단계가 부르는 도구를 스크립트 이름으로 나눠 흉내 낸다. pdf 는 평문이면 %PDF, 아니면 보호 선두."""
    def __init__(self, fail=None, pdf_plain=True):
        self.write, self.front, self.hwpx = FakeWrite(), FakeFront(rc=1 if fail == "front" else 0), FakeHwpx()
        self.ops, self.fail, self.pdf_plain = [], fail, pdf_plain

    def __call__(self, cmd, timeout):
        name = os.path.basename(cmd[1])
        if name in ("fake_write.py", "write_doc.py"):
            self.ops.append("gate" if name == "fake_write.py" else "write")
            return self.write(cmd, timeout)
        if name == "front_doc.py":
            self.ops.append("front")
            return self.front(cmd, timeout)
        op = cmd[2]
        self.ops.append(op)
        if op == "pdf":
            opts = {c.split("=", 1)[0]: c.split("=", 1)[1] for c in cmd if c.startswith("--") and "=" in c}
            with open(opts["--log"], "w", encoding="utf-8") as f:
                f.write("# pdf 기록\n")
            with open(opts["--out"], "wb") as f:
                f.write(b"%PDF-1.7 ...." if self.pdf_plain and "--allow-plaintext" in cmd else b"BMS DocuRay....")
            return 0, "저장 %s\n" % opts["--out"]
        return self.hwpx(cmd, timeout)


class Clock:
    """가짜 시계 — sleep 이 시간을 민다."""
    def __init__(self):
        self.t = 1000.0
        self.slept = []

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.slept.append(s)
        self.t += s


def busy_seq(*vals):
    """차례로 값을 내고, 다 쓰면 마지막 값을 되풀이하는 Hwp.exe 조회."""
    seq = list(vals)

    def busy():
        return seq.pop(0) if len(seq) > 1 else seq[0]
    return busy


class PublishBase(InsertBase):
    def setUp(self):
        InsertBase.setUp(self)
        with open(os.path.join(self.runtime, "front_doc.py"), "w") as f:
            f.write("# fake\n")
        self.write_pin()
        os.makedirs(os.path.join(self.root, "output_docs", "templates"))
        os.makedirs(os.path.join(self.root, "output_docs", "W"))
        with open(os.path.join(self.root, "output_docs", "templates", "t.hwpx"), "wb") as f:
            f.write(b"BMS DocuRay....")
        with open(os.path.join(self.root, "output_docs", "W", "ts.json"), "w") as f:
            f.write("{}")
        self.spec("output_docs/W/W_spec.md", WRITE_SPEC)

    def pub(self, args=None, runner=None, waiter=None):
        runner = runner or FakeAll()
        r = req("publish", "output_docs/W/W_spec.md", args if args is not None else {"plaintext": True})
        res = core.handle_request(self.root, raw(r), r["id"], PY, self.scripts, runner, None, waiter)
        return res, runner

    def exists(self, rel):
        return os.path.exists(os.path.join(self.root, rel))

    def sub(self, sid):
        with open(os.path.join(self.root, "bridge", "outbox", sid + ".json"), encoding="utf-8") as f:
            return json.load(f)


class TestPublish(PublishBase):
    def test_one_request_writes_front_and_pdf(self):
        res, rn = self.pub()
        self.assertEqual(res["status"], "ok", res)
        self.assertEqual([s["op"] for s in res["steps"]], ["write", "front", "pdf"])
        self.assertEqual(rn.ops, ["gate", "write", "front", "pdf"])
        self.assertEqual(res["names"], {"write": "output_docs/W/W_본문.hwpx", "front": "output_docs/W/W.hwpx",
                                        "final": "output_docs/W/W.hwpx", "pdf": "output_docs/W/W.pdf"})
        self.assertEqual(res["final"], "output_docs/W/W.hwpx")
        for rel in ("output_docs/W/W_본문.hwpx", "output_docs/W/W.hwpx", "output_docs/W/W.pdf"):
            self.assertTrue(self.exists(rel), rel)
        self.assertTrue(res["drm_signature"])                 # 최종본은 보호본(보호 템플릿)
        self.assertTrue(res["plaintext_outputs"])             # PDF 는 사용자가 허용한 평문 사본
        self.assertTrue(res["protection_required"])
        for s in res["steps"]:                                # 단계마다 보통 요청 기록: done·outbox·감사
            self.assertEqual(s["status"], "ok")
            self.assertTrue(core.ID_RE.match(s["id"]))
            self.assertEqual(self.sub(s["id"])["parent"], RID)
            self.assertTrue(os.path.isfile(os.path.join(self.root, "bridge", "done", s["id"] + ".json")))
        audit = [json.loads(x) for x in open(os.path.join(self.root, "bridge", "audit.jsonl"), encoding="utf-8")]
        self.assertEqual([a["op"] for a in audit if a.get("parent") == RID], ["write", "front", "pdf"])
        paths = [o["path"] for o in res["outputs"]]
        self.assertIn("output_docs/W/W.pdf", paths)
        self.assertNotIn("SECRET-BODY", json.dumps(res, ensure_ascii=False))
        spec = open(os.path.join(self.root, "output_docs", "W", "W_spec.md"), encoding="utf-8").read()
        self.assertEqual(spec, WRITE_SPEC)                    # 명세 파일은 그대로(머리 out 은 사본에서만 바꾼다)

    def test_front_gets_write_output_and_pdf_gets_final(self):
        res, rn = self.pub({"cover": "output_docs/templates/t.hwpx", "plaintext": True})
        self.assertEqual(res["status"], "ok", res)
        front = rn.front.calls[0]
        self.assertEqual(front[2], os.path.realpath(os.path.join(self.root, "output_docs", "W", "W_본문.hwpx")))
        self.assertIn("--cover=" + os.path.realpath(os.path.join(self.root, "output_docs", "templates", "t.hwpx")), front)
        self.assertEqual(self.sub(res["steps"][2]["id"])["path"], "output_docs/W/W.hwpx")

    def test_replace_runs_search_first(self):
        res, rn = self.pub({"replace": {"{{과제명}}": "과제", "a,b": "c"}, "plaintext": True})
        self.assertEqual(res["status"], "ok", res)
        self.assertEqual([s["op"] for s in res["steps"]], ["write", "front", "search", "replace", "pdf"])
        self.assertEqual(res["names"]["front"], "output_docs/W/W_목차.hwpx")
        self.assertEqual(res["names"]["replace"], "output_docs/W/W.hwpx")
        search_id = res["steps"][2]["id"]
        with open(os.path.join(self.root, "bridge", "done", res["steps"][3]["id"] + ".json"), encoding="utf-8") as f:
            rep = json.load(f)
        self.assertEqual(rep["args"]["search_id"], search_id)
        with open(os.path.join(self.root, "bridge", "done", search_id + ".json"), encoding="utf-8") as f:
            pat = json.load(f)["args"]["pattern"]
        self.assertEqual(core.split_patterns(pat), ["{{과제명}}", "a,b"])   # 쉼표가 든 키도 그대로 찾는다

    def test_no_front_no_pdf(self):
        res, rn = self.pub({"front": False, "pdf": False})
        self.assertEqual(res["status"], "ok", res)
        self.assertEqual([s["op"] for s in res["steps"]], ["write"])
        self.assertEqual(res["names"], {"write": "output_docs/W/W.hwpx", "final": "output_docs/W/W.hwpx"})

    def test_new_version_when_name_taken(self):
        with open(os.path.join(self.root, "output_docs", "W", "W.pdf"), "wb") as f:
            f.write(b"%PDF-old")
        res, _ = self.pub()
        self.assertEqual(res["status"], "ok", res)
        self.assertEqual(res["names"], {"write": "output_docs/W/W_r2_본문.hwpx", "front": "output_docs/W/W_r2.hwpx",
                                        "final": "output_docs/W/W_r2.hwpx", "pdf": "output_docs/W/W_r2.pdf"})
        self.assertIn("새 판", res["notes"][0])
        self.assertEqual(open(os.path.join(self.root, "output_docs", "W", "W.pdf"), "rb").read(), b"%PDF-old")
        res, _ = self.pub()                                   # 한 번 더 — _r2 도 있으니 _r3
        self.assertEqual(res["final"], "output_docs/W/W_r3.hwpx")

    def test_version_suffix_in_name_is_raised(self):
        res, _ = self.pub({"out": "output_docs/W/W_r7.hwpx", "pdf": False})
        self.assertEqual(res["final"], "output_docs/W/W_r7.hwpx")
        res, _ = self.pub({"out": "output_docs/W/W_r7.hwpx", "pdf": False})
        self.assertEqual(res["final"], "output_docs/W/W_r8.hwpx")

    def test_new_version_off_rejects(self):
        open(os.path.join(self.root, "output_docs", "W", "W_본문.hwpx"), "wb").close()
        self.rejects(req("publish", "output_docs/W/W_spec.md", {"new_version": False}), contains="이미 있다")

    def test_stops_at_failed_step_and_keeps_earlier_output(self):
        res, rn = self.pub(runner=FakeAll(fail="front"))
        self.assertEqual(res["status"], "error")
        self.assertEqual([s["op"] for s in res["steps"]], ["write", "front"])
        self.assertNotIn("pdf", rn.ops)
        self.assertIn("front 단계에서 멈췄다", res["notes"][0])
        self.assertTrue(self.exists("output_docs/W/W_본문.hwpx"))
        self.assertFalse(self.exists("output_docs/W/W.pdf"))

    def test_restrictions(self):
        for args, msg in (({"front": False, "cover": "output_docs/templates/t.hwpx"}, "front"),
                          ({"out": "output_docs/W/W.docx"}, ".hwpx"),
                          ({"out": "reference/W.hwpx"}, "아래에만"),
                          ({"replace": {"x" * 150: "a", "y" * 60: "b"}}, "너무 길다"),
                          ({"no_toc": True}, "cover"),
                          ({"bogus": 1}, "허용하지 않는 인자")):
            self.rejects(req("publish", "output_docs/W/W_spec.md", args), contains=msg)
        self.rejects(req("publish", "reference/form.hwpx", {}), contains="확장자")

    def test_front_tool_pin(self):
        with open(os.path.join(self.runtime, "front_doc.py"), "a") as f:
            f.write("# changed\n")
        self.rejects(req("publish", "output_docs/W/W_spec.md", {}), contains="지문")
        self.rejects(req("publish", "output_docs/W/W_spec.md", {"front": False}), contains="지문")  # 지문은 runtime 폴더 전체


class TestWriteOut(PublishBase):
    def test_write_out_overrides_head_in_the_copy_only(self):
        r = req("write", "output_docs/W/W_spec.md", {"out": "output_docs/W/other.hwpx"})
        rn = FakeWrite()
        res = core.handle_request(self.root, raw(r), r["id"], PY, self.scripts, rn, None)
        self.assertEqual(res["status"], "ok", res)
        self.assertTrue(self.exists("output_docs/W/other.hwpx"))
        self.assertFalse(self.exists("output_docs/W/W.hwpx"))
        self.assertEqual(open(os.path.join(self.root, "output_docs", "W", "W_spec.md"), encoding="utf-8").read(), WRITE_SPEC)
        self.rejects(req("write", "output_docs/W/W_spec.md", {"out": "output_docs/W/other.hwpx"}), contains="이미 있다")


class TestHwpWait(PublishBase):
    def waiter(self, busy, max_wait=60):
        self.clock = Clock()
        self.states = []
        return core.HwpWaiter(max_wait=max_wait, poll=5, busy=busy, sleep=self.clock.sleep, clock=self.clock,
                              on_state=self.states.append)

    def pdf_req(self):
        return req("pdf", "reference/form.hwpx", {"out": "output_docs/f.pdf"})

    def test_waits_until_hwp_closes_then_runs(self):
        w = self.waiter(busy_seq(True, True, False))
        rn = FakeAll()
        res = core.handle_request(self.root, raw(self.pdf_req()), RID, PY, self.scripts, rn, None, w)
        self.assertEqual(res["status"], "ok", res)
        self.assertEqual(rn.ops, ["pdf"])
        self.assertEqual(res["hwp_wait_sec"], 10.0)
        self.assertEqual([s["state"] for s in self.states], ["hwp_wait", "running"])

    def test_gives_up_without_running(self):
        w = self.waiter(busy_seq(True), max_wait=20)
        rn = FakeAll()
        res = core.handle_request(self.root, raw(self.pdf_req()), RID, PY, self.scripts, rn, None, w)
        self.assertEqual(res["status"], "error")
        self.assertEqual(rn.ops, [])                          # 한/글을 띄우지 않았다
        self.assertIn("켜져 있어 실행하지 않았다", res["notes"][0])
        self.assertEqual(self.states[-1]["state"], "hwp_wait_timeout")
        self.assertFalse(self.exists("output_docs/f.pdf"))

    def test_write_gate_runs_before_waiting(self):
        w = self.waiter(busy_seq(True), max_wait=10)
        rn = FakeAll()
        res = core.handle_request(self.root, raw(req("write", "output_docs/W/W_spec.md", {})), RID, PY, self.scripts,
                                  rn, None, w)
        self.assertEqual(res["status"], "error")
        self.assertEqual(rn.ops, ["gate"])                    # 가짜 쓰기(한/글 없음)는 돌고, 실제 쓰기 앞에서 기다렸다
        self.assertEqual([o["path"] for o in res["outputs"]], ["bridge/quarantine/%s_fake.json" % RID])
        self.assertFalse(os.path.exists(os.path.join(self.root, "bridge", "work", RID + "_spec.md")))  # 사본은 지운다

    def test_no_wait_when_off_or_for_non_hwp_ops(self):
        w = self.waiter(busy_seq(True), max_wait=0)
        rn = FakeAll()
        res = core.handle_request(self.root, raw(self.pdf_req()), RID, PY, self.scripts, rn, None, w)
        self.assertEqual(res["status"], "ok", res)
        self.assertEqual(self.clock.slept, [])
        self.assertNotIn("pdf", core.NO_HWP_OPS)
        self.assertIn("sdd", core.NO_HWP_OPS)
        self.assertIn("icd", core.NO_HWP_OPS)

    def test_retry_when_hwp_opened_between_check_and_start(self):
        calls = []

        def runner(cmd, timeout):
            calls.append(cmd)
            if len(calls) == 1:
                return 2, "중단(종료코드 2): 한/글이 이미 실행 중이다\n"
            return FakeAll()(cmd, timeout)
        w = self.waiter(busy_seq(False, True, True, False))   # 실행 앞: 꺼짐 → 실패 뒤: 켜짐 → 기다림 → 꺼짐
        res = core.handle_request(self.root, raw(self.pdf_req()), RID, PY, self.scripts, runner, None, w)
        self.assertEqual(res["status"], "ok", res)
        self.assertEqual(len(calls), 2)
        self.assertTrue(res["hwp_retry"])

    def test_no_retry_when_failure_is_not_about_hwp(self):
        calls = []

        def runner(cmd, timeout):
            calls.append(cmd)
            return 1, "중단(종료코드 1): 검증 실패\n"
        w = self.waiter(busy_seq(False))
        res = core.handle_request(self.root, raw(self.pdf_req()), RID, PY, self.scripts, runner, None, w)
        self.assertEqual(res["status"], "error")
        self.assertEqual(len(calls), 1)
        self.assertNotIn("hwp_retry", res)

    def test_publish_steps_each_wait(self):
        w = self.waiter(busy_seq(True, False))
        res, rn = self.pub(waiter=w)
        self.assertEqual(res["status"], "ok", res)
        self.assertEqual(res["steps"][0].get("hwp_wait_sec"), 5.0)
        self.assertEqual(res["hwp_wait_sec"], 5.0)

    def test_heartbeat_carries_state_and_client_reads_it(self):
        worker.heartbeat(self.root, 1, "auto", {"id": RID, "op": "pdf", "state": "hwp_wait"})
        self.assertEqual(client.worker_state(self.root)["state"], "hwp_wait")
        worker.heartbeat(self.root, 2, "auto")
        self.assertIsNone(client.worker_state(self.root))

    def test_real_hwp_query_is_safe(self):
        self.assertIn(core.hwp_running(), (True, False))


class TestClientCheck(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="pub_c_")
        os.makedirs(os.path.join(self.root, "output_docs"))
        with open(os.path.join(self.root, "output_docs", "D.pdf"), "wb") as f:
            f.write(b"%PDF-1.7")
        self.tool = os.path.join(self.root, "fake_check.py")
        self.old = client.CHECK_PDF
        self.addCleanup(setattr, client, "CHECK_PDF", self.old)
        client.CHECK_PDF = self.tool

    def tearDown(self):
        import shutil
        shutil.rmtree(self.root, ignore_errors=True)

    def tool_exits(self, rc):
        with open(self.tool, "w") as f:
            f.write("import sys\nsys.exit(%d)\n" % rc)

    def test_check_result_sets_exit_code(self):
        res = {"op": "publish", "status": "ok", "names": {"pdf": "output_docs/D.pdf"}, "plaintext_outputs": True}
        self.tool_exits(0)
        self.assertEqual(client.check_published(self.root, res), 0)
        self.tool_exits(1)
        self.assertEqual(client.check_published(self.root, res), 5)

    def test_skips_protected_or_missing(self):
        self.tool_exits(1)
        self.assertEqual(client.check_published(self.root, {"names": {"pdf": "output_docs/D.pdf"}}), 0)   # 보호 PDF
        self.assertEqual(client.check_published(self.root, {"names": {}}), 0)                             # PDF 단계 없음
        client.CHECK_PDF = os.path.join(self.root, "none.py")
        self.assertEqual(client.check_published(self.root, {"names": {"pdf": "output_docs/D.pdf"},
                                                            "plaintext_outputs": True}), 0)


if __name__ == "__main__":
    unittest.main()
