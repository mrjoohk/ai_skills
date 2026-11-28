# -*- coding: utf-8 -*-
"""hwpx 백엔드 시험 (Linux 에서 완결 — 한/글·COM 없이 가짜 실행기 사용).

    python3 -m unittest discover -s .claude/skills/office-drm-bridge/tests -v

층: 1) 정상 경로  2) 음성 대조  3) 변이(통제를 끄면 대응 시험이 실패한다)
"""
import json
import os
import shutil
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
sys.path.insert(0, HERE)
import bridge_core as core      # noqa: E402
import bridge_worker as worker  # noqa: E402
from test_bridge import make_root as make_office_root, req, raw  # noqa: E402

PY = "python"
RID = "261016_120000_ab12"
RID2 = "261016_120001_cd34"
RID3 = "261016_120002_ef56"


def make_root():
    root = make_office_root()
    for f in ("reference/form.hwpx", "reference/old.hwp", "reference/other.hwpx", "review_docs/plain.hwpx",
              ".git/a.hwpx", "bridge/quarantine/x.hwpx"):
        with open(os.path.join(root, f), "wb") as fh:
            fh.write(b"BMS DocuRay....")
    return root


class FakeHwpx:
    """hwpx_drm.py 흉내: --md-dir/--log/--out 파일을 만들고 상태 줄과 (새면 안 되는) 본문 줄을 낸다."""
    def __init__(self, protect=True, rc=0, make_out=True):
        self.calls, self.protect, self.rc, self.make_out = [], protect, rc, make_out
        self.timeouts = []

    def __call__(self, cmd, timeout):
        assert isinstance(cmd, list)
        self.calls.append(cmd)
        self.timeouts.append(timeout)
        op, src = cmd[2], cmd[3]
        opts = {c.split("=", 1)[0]: c.split("=", 1)[1] for c in cmd if c.startswith("--") and "=" in c}
        if "--log" in opts:
            with open(opts["--log"], "w", encoding="utf-8") as f:
                f.write("# hwpx-drm 실행 기록\n")
        if "--md-dir" in opts:
            os.makedirs(opts["--md-dir"], exist_ok=True)
            stem = os.path.splitext(os.path.basename(src))[0]
            with open(os.path.join(opts["--md-dir"], "%s.%s.md" % (stem, op)), "w", encoding="utf-8") as f:
                f.write("# 문서 본문 SECRET-BODY\n")
        out = "SECRET-BODY 한/글 본문 줄\n표 3개 · 격자 불일치 0\n개요 문단 2개\n"
        if "--out" in opts and self.make_out and self.rc in (0, 1):
            with open(opts["--out"], "wb") as f:
                f.write((b"BMS DocuRay" if self.protect else b"PK\x03\x04") + b"....")
            out += "저장 %s · 선두 DOCURAY · 다시 열기 True\n" % opts["--out"]
        if self.rc:
            out += "중단(종료코드 %d): 가짜 오류\n" % self.rc
        return (self.rc, out)


class Base(unittest.TestCase):
    def setUp(self):
        self.root = make_root()
        self.scripts_dir = tempfile.mkdtemp(prefix="hwpx_scripts_")
        with open(os.path.join(self.scripts_dir, "hwpx_drm.py"), "w") as f:
            f.write("# fake\n")
        self.scripts = {"read": "/s/r.py", "write": "/s/w.py", "hwpx": os.path.join(self.scripts_dir, "hwpx_drm.py")}

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)
        shutil.rmtree(self.scripts_dir, ignore_errors=True)

    def run_req(self, r, runner=None, confirm=None):
        runner = runner or FakeHwpx()
        res = core.handle_request(self.root, raw(r), r["id"], PY, self.scripts, runner, confirm)
        return res, runner

    def via_worker(self, r, runner=None):
        runner = runner or FakeHwpx()
        name = r["id"] + ".json"
        with open(os.path.join(self.root, "bridge", "inbox", name), "wb") as f:
            f.write(raw(r))
        return worker.process_one(self.root, name, PY, None, runner, self.scripts), runner

    def do_search(self, pattern="{{과제명}},○○○", rid=RID, path="reference/form.hwpx"):
        res, _ = self.via_worker(req("search", path, {"pattern": pattern}, rid=rid))
        self.assertEqual(res["status"], "ok", res)
        return rid

    def rejects(self, r, contains=None):
        with self.assertRaises(core.Reject) as cm:
            core.validate_request(raw(r), r["id"], self.root)
        if contains:
            self.assertIn(contains, str(cm.exception))


class TestHwpxNormal(Base):
    def test_inspect_command(self):
        res, rn = self.run_req(req("inspect", "reference/form.hwpx"))
        self.assertEqual(res["status"], "ok", res)
        cmd = rn.calls[0]
        self.assertEqual(cmd[:3], [PY, self.scripts["hwpx"], "inspect"])
        self.assertTrue(cmd[3].replace("\\", "/").endswith("reference/form.hwpx"))
        self.assertIn("--timeout=%d" % core.HWPX_COM_TIMEOUT, cmd)
        self.assertTrue(any(c.startswith("--md-dir=") and "%s_md" % RID in c for c in cmd))
        self.assertTrue(any(c.startswith("--log=") and "quarantine" in c for c in cmd))
        self.assertNotIn("--json", cmd)                    # --json 은 본문(개요 글)을 표준출력으로 낸다
        paths = [o["path"] for o in res["outputs"]]
        self.assertIn("bridge/quarantine/%s_md/form.inspect.md" % RID, paths)
        self.assertEqual(res["exit_meaning"], "성공")
        self.assertEqual(len(res["src_sha256"]), 64)
        self.assertEqual(rn.timeouts[0], core.HWPX_TIMEOUT_SEC)

    def test_stdout_tail_has_status_only(self):
        res, _ = self.run_req(req("inspect", "reference/form.hwpx"))
        text = json.dumps(res, ensure_ascii=False)
        self.assertNotIn("SECRET-BODY", text)
        self.assertIn("격자 불일치 0", res["stdout_tail"])

    def test_search_tables_verify_fields_outline(self):
        res, rn = self.run_req(req("search", "reference/form.hwpx", {"pattern": "-헬기,Heli"}))
        self.assertIn("--pattern=-헬기,Heli", rn.calls[0])
        res, rn = self.run_req(req("tables", "reference/form.hwpx", {"table": "s0.t3"}, rid=RID2))
        self.assertIn("--table=s0.t3", rn.calls[0])
        res, rn = self.run_req(req("verify", "reference/form.hwpx", rid=RID3))
        self.assertFalse([c for c in rn.calls[0] if c.startswith("--md-dir")])
        self.assertEqual(rn.calls[0][2], "verify")
        for op, rid in (("fields", "261016_120003_0001"), ("outline", "261016_120004_0002")):
            res, rn = self.run_req(req(op, "reference/form.hwpx", rid=rid))
            self.assertEqual(rn.calls[0][2], op)
            self.assertEqual(res["status"], "ok")

    def test_fill_default_out_map_file_and_log(self):
        seen = {}

        class R(FakeHwpx):
            def __call__(s, cmd, timeout):
                m = [c for c in cmd if c.startswith("--map=")][0][6:]
                seen["map"] = json.load(open(m, encoding="utf-8"))
                seen["map_path"] = m
                return FakeHwpx.__call__(s, cmd, timeout)
        res, rn = self.run_req(req("fill", "reference/form.hwpx", {"map": {"과제명": "첫 줄\n둘째 줄"}}), R())
        self.assertEqual(res["status"], "ok", res)
        self.assertEqual(seen["map"], {"과제명": "첫 줄\n둘째 줄"})
        self.assertFalse(os.path.exists(seen["map_path"]))                     # 값 파일은 지워진다
        cmd = rn.calls[0]
        out = [c for c in cmd if c.startswith("--out=")][0][6:]
        self.assertTrue(out.replace("\\", "/").endswith("output_docs/form_out.hwpx"))
        self.assertTrue(res["drm_signature"])
        self.assertTrue(any(c.startswith("--log=") and "outbox" in c for c in cmd))
        for bad in ("--force", "--overwrite", "--allow-running", "--json"):
            self.assertNotIn(bad, cmd)

    def test_hwp_source_defaults_to_hwpx_output(self):
        res, rn = self.run_req(req("fill", "reference/old.hwp", {"map": {"a": "b"}}))
        out = [c for c in rn.calls[0] if c.startswith("--out=")][0][6:]
        self.assertTrue(out.replace("\\", "/").endswith("output_docs/old_out.hwpx"), out)

    def test_replace_after_search_via_worker(self):
        sid = self.do_search()
        res, rn = self.via_worker(req("replace", "reference/form.hwpx",
                                      {"map": {"{{과제명}}": "OOO"}, "search_id": sid}, rid=RID2))
        self.assertEqual(res["status"], "ok", res)
        self.assertEqual(rn.calls[0][2], "replace")
        self.assertNotIn("--search-id", " ".join(rn.calls[0]))              # 선행조건은 명령줄에 나가지 않는다

    def test_exit_codes_are_explained(self):
        for rc, word in ((1, "검증"), (2, "사전조건"), (3, "평문"), (4, "열기"), (5, "시간 초과"), (6, "COM")):
            res, _ = self.run_req(req("verify", "reference/form.hwpx", rid="261016_1200%02d_00%02x" % (rc, rc)),
                                  FakeHwpx(rc=rc))
            self.assertEqual(res["status"], "error")
            self.assertIn(word, res["exit_meaning"])

    def test_bridge_timeout_is_explained(self):
        res, _ = self.run_req(req("verify", "reference/form.hwpx"), lambda cmd, t: (-9, "FAILED: 시간 초과"))
        self.assertEqual(res["status"], "error")
        self.assertIn("Hwp.exe", res["exit_meaning"])

    def test_plaintext_result_is_quarantined(self):
        res, _ = self.run_req(req("fill", "reference/form.hwpx", {"map": {"a": "b"}}), FakeHwpx(protect=False))
        self.assertEqual(res["status"], "error")
        self.assertFalse(os.path.exists(os.path.join(self.root, "output_docs", "form_out.hwpx")))
        self.assertTrue(os.path.exists(os.path.join(self.root, "bridge", "quarantine", "%s_plaintext_out.hwpx" % RID)))
        self.assertIn("quarantine", res["notes"][0])

    def test_success_without_output_is_error(self):
        res, _ = self.run_req(req("fill", "reference/form.hwpx", {"map": {"a": "b"}}), FakeHwpx(make_out=False))
        self.assertEqual(res["status"], "error")

    def test_backend_fingerprint(self):
        res, _ = self.run_req(req("verify", "reference/form.hwpx"))
        self.assertEqual(res["backend_sha256"], core.tree_sha(self.scripts_dir))
        self.assertEqual(len(res["backend_sha256"]), 16)

    def test_purge_removes_md_dir_and_plaintext(self):
        self.run_req(req("inspect", "reference/form.hwpx"))
        self.run_req(req("fill", "reference/form.hwpx", {"map": {"a": "b"}}, rid=RID2), FakeHwpx(protect=False))
        q = os.path.join(self.root, "bridge", "quarantine")
        self.assertIn("%s_md" % RID, os.listdir(q))
        res, _ = self.run_req(req("purge", None, {"target_id": RID}, rid=RID3))
        self.assertEqual(res["status"], "ok")
        left = os.listdir(q)
        self.assertFalse([n for n in left if n.startswith(RID + "_")])
        self.assertTrue([n for n in left if n.startswith(RID2 + "_")])         # 다른 id 는 그대로
        core.purge_target(self.root, RID2)
        self.assertFalse([n for n in os.listdir(q) if n.startswith(RID2 + "_")])
        self.assertIn("x.hwpx", os.listdir(q))                                  # id 로 시작하지 않는 파일은 그대로

    def test_purge_old_removes_old_dirs_only(self):
        self.run_req(req("inspect", "reference/form.hwpx"))
        d = os.path.join(self.root, "bridge", "quarantine", "%s_md" % RID)
        old = time.time() - 48 * 3600
        for n in os.listdir(d):
            os.utime(os.path.join(d, n), (old, old))
        os.utime(d, (old, old))
        self.run_req(req("inspect", "reference/form.hwpx", rid=RID2))
        gone = core.purge_old(self.root, 24)
        self.assertEqual(gone, ["bridge/quarantine/%s_md" % RID])
        self.assertTrue(os.path.isdir(os.path.join(self.root, "bridge", "quarantine", "%s_md" % RID2)))

    def test_worker_audit_has_path_and_backend_op(self):
        res, _ = self.via_worker(req("inspect", "reference/form.hwpx"))
        rec = [json.loads(x) for x in open(os.path.join(self.root, "bridge", "audit.jsonl"), encoding="utf-8")][-1]
        self.assertEqual(rec["op"], "inspect")
        self.assertEqual(rec["path"], "reference/form.hwpx")
        self.assertTrue(rec["outputs"])

    def test_office_still_routed_to_office_scripts(self):
        r = req("read", "reference/doc.xlsx")
        rn = FakeHwpx()
        core.handle_request(self.root, raw(r), r["id"], PY, self.scripts, rn, None)
        self.assertEqual(rn.calls[0][1], "/s/r.py")


class TestHwpxNegative(Base):
    def test_ops_do_not_cross_backends(self):
        self.rejects(req("read", "reference/form.hwpx"), contains="한/글")
        self.rejects(req("dump", "reference/form.hwpx"), contains="한/글")
        self.rejects(req("protect", "reference/form.hwpx"), contains="한/글")
        self.rejects(req("inspect", "reference/doc.xlsx"), contains="오피스")
        self.rejects(req("verify", "reference/doc.xlsx"), contains="오피스")

    def test_unknown_and_dangerous_args(self):
        for a in ({"json": True}, {"overwrite": True}, {"force": True}, {"allow_running": True},
                  {"md_dir": "x"}, {"timeout": 1}, {"log": "x"}):
            self.rejects(req("inspect", "reference/form.hwpx", a), contains="허용하지 않는 인자")
        self.rejects(req("fill", "reference/form.hwpx", {"map": {"a": "b"}, "force": True}), contains="허용하지 않는 인자")
        self.rejects(req("fill", "reference/form.hwpx", {"map": {"a": "b"}, "overwrite": True}), contains="허용하지 않는 인자")

    def test_required_and_types(self):
        self.rejects(req("search", "reference/form.hwpx", {}), contains="필수")
        self.rejects(req("fill", "reference/form.hwpx", {}), contains="필수")
        self.rejects(req("tables", "reference/form.hwpx", {"table": "s0.t3; calc"}))
        self.rejects(req("tables", "reference/form.hwpx", {"table": "../x"}))
        self.rejects(req("fill", "reference/form.hwpx", {"map": {"a": 1}}))
        self.rejects(req("fill", "reference/form.hwpx", {"map": {}}))
        self.rejects(req("search", "reference/form.hwpx", {"pattern": "a\x00b"}))

    def test_extension_and_paths(self):
        open(os.path.join(self.root, "reference", "a.txt"), "w").write("x")
        self.rejects(req("inspect", "reference/a.txt"), contains="확장자")
        self.rejects(req("inspect", ".git/a.hwpx"), contains="입력")
        self.rejects(req("inspect", "bridge/quarantine/x.hwpx"), contains="입력")
        self.rejects(req("inspect", "reference/none.hwpx"), contains="없다")
        self.rejects(req("inspect", "../outside.hwpx"))
        self.rejects(req("inspect", "/etc/passwd.hwpx"))

    def test_out_restrictions(self):
        ok = {"map": {"a": "b"}}
        self.rejects(req("fill", "reference/form.hwpx", dict(ok, out="reference/x.hwpx")), contains="아래에만")
        self.rejects(req("fill", "reference/form.hwpx", dict(ok, out="output_docs/x.xlsx")), contains="확장자")
        self.rejects(req("fill", "reference/form.hwpx", dict(ok, out="../x.hwpx")))
        self.rejects(req("fill", "reference/form.hwpx", dict(ok, out="review_docs/plain.hwpx")), contains="이미 있다")
        self.rejects(req("fill", "reference/form.hwpx", dict(ok, out="nodir/x.hwpx")))
        open(os.path.join(self.root, "output_docs", "form_out.hwpx"), "wb").write(b"x")
        self.rejects(req("fill", "reference/form.hwpx", ok), contains="이미 있다")

    def test_replace_requires_search(self):
        m = {"map": {"{{과제명}}": "OOO"}}
        self.rejects(req("replace", "reference/form.hwpx", m), contains="필수")
        self.rejects(req("replace", "reference/form.hwpx", dict(m, search_id="261016_999999_ffff")), contains="search_id")
        self.rejects(req("replace", "reference/form.hwpx", dict(m, search_id="not-an-id")))

    def test_replace_precondition_details(self):
        sid = self.do_search("{{과제명}},○○○")
        good = {"map": {"{{과제명}}": "OOO"}, "search_id": sid}
        core.validate_request(raw(req("replace", "reference/form.hwpx", good, rid=RID2)), RID2, self.root)
        # 찾지 않은 키
        self.rejects(req("replace", "reference/form.hwpx", {"map": {"{{책임자}}": "x"}, "search_id": sid}, rid=RID2),
                     contains="search 하지 않은 키")
        # 다른 파일
        self.rejects(req("replace", "reference/other.hwpx", good, rid=RID2), contains="다른 파일")
        # 파일이 바뀜
        with open(os.path.join(self.root, "reference", "form.hwpx"), "ab") as f:
            f.write(b"changed")
        self.rejects(req("replace", "reference/form.hwpx", good, rid=RID2), contains="바뀌었다")

    def test_replace_key_with_comma(self):
        """검색어 안의 쉼표는 '\\,' — 쉼표 든 바꿀 글자도 search 로 위치를 본 뒤 replace 할 수 있다(P-052)."""
        sid = self.do_search("기동헬기 경로설정\\, 지상작전부대 경로설정,○○○")
        key = "기동헬기 경로설정, 지상작전부대 경로설정"
        core.validate_request(raw(req("replace", "reference/form.hwpx", {"map": {key: key + ", 무인기 고장"},
                                                                         "search_id": sid}, rid=RID2)), RID2, self.root)
        # 쉼표를 그대로 쓴 search 는 두 검색어로 나뉘어 그 키를 찾지 않은 것이다
        sid2 = self.do_search("기동헬기 경로설정, 지상작전부대 경로설정", rid=RID3)
        self.rejects(req("replace", "reference/form.hwpx", {"map": {key: "x"}, "search_id": sid2},
                         rid="261016_120009_0009"), contains="search 하지 않은 키")

    def test_split_patterns(self):
        sp = core.split_patterns
        for text, want in (("a,b", ["a", "b"]), ("가\\, 나,다", ["가, 나", "다"]), ("x\\\\,y", ["x\\", "y"]),
                           ("C:\\p\\a,b", ["C:\\p\\a", "b"]), (" , a ,", ["a"]), ("끝\\", ["끝\\"])):
            self.assertEqual(sp(text), want, text)

    def test_replace_rejects_failed_or_non_search_ref(self):
        res, _ = self.via_worker(req("search", "reference/form.hwpx", {"pattern": "x"}), FakeHwpx(rc=4))
        self.assertEqual(res["status"], "error")
        self.rejects(req("replace", "reference/form.hwpx", {"map": {"x": "y"}, "search_id": RID}, rid=RID2),
                     contains="성공한 search")
        res, _ = self.via_worker(req("inspect", "reference/form.hwpx", rid=RID3))
        self.rejects(req("replace", "reference/form.hwpx", {"map": {"x": "y"}, "search_id": RID3}, rid="261016_120009_0009"),
                     contains="성공한 search")

    def test_replace_rejects_stale_search(self):
        sid = self.do_search()
        outp = os.path.join(self.root, "bridge", "outbox", sid + ".json")
        old = time.time() - 25 * 3600
        os.utime(outp, (old, old))
        self.rejects(req("replace", "reference/form.hwpx", {"map": {"○○○": "x"}, "search_id": sid}, rid=RID2),
                     contains="24시간")

    def test_rejected_never_calls_runner(self):
        rn = FakeHwpx()
        res, _ = self.run_req(req("replace", "reference/form.hwpx", {"map": {"a": "b"}}), rn)
        self.assertEqual(res["status"], "rejected")
        self.assertEqual(rn.calls, [])

    def test_confirm_denied_never_calls_runner(self):
        rn = FakeHwpx()
        res, _ = self.run_req(req("inspect", "reference/form.hwpx"), rn, confirm=lambda r, p: False)
        self.assertEqual(res["status"], "denied")
        self.assertEqual(rn.calls, [])

    def test_runner_exception_does_not_escape(self):
        def boom(cmd, t):
            raise OSError("boom")
        res, _ = self.run_req(req("inspect", "reference/form.hwpx"), boom)
        self.assertEqual(res["status"], "error")


SPEC_OK = ("<!-- 메모 안의 ](hwpx:없는/x.hwpx#1) 는 도구처럼 지우고 본다 -->\n##### 새 절\n1) 단계.\n"
           "![캡션](hwpx:reference/other.hwpx#2 \"50x30\")\n")


class FakeInsert:
    """insert_doc.py 흉내: --report 보고(본문 글자)와 --out 보호본을 만들고 결과 줄을 낸다."""
    def __init__(self, protect=True, rc=0, make_out=True):
        self.calls, self.protect, self.rc, self.make_out, self.timeouts = [], protect, rc, make_out, []

    def __call__(self, cmd, timeout):
        self.calls.append(cmd)
        self.timeouts.append(timeout)
        opts = {c.split("=", 1)[0]: c.split("=", 1)[1] for c in cmd if c.startswith("--") and "=" in c}
        with open(opts["--report"], "w", encoding="utf-8") as f:
            f.write("# 끼워 넣기 보고 SECRET-BODY\n")
        self.spec_seen = open(opts["--spec"], encoding="utf-8").read() if os.path.isfile(opts["--spec"]) else None
        if self.make_out and self.rc in (0, 1):
            with open(opts["--out"], "wb") as f:
                f.write((b"BMS DocuRay" if self.protect else b"PK\x03\x04") + b"....")
        line = "OK — %s" % opts["--out"] if self.rc == 0 else "FAIL — 넣은 문단이 명세와 다르다 SECRET-BODY"
        return self.rc, "SECRET-BODY 본문 줄\n경고: 보안승인 모듈 미등록\n%s\n보고: %s\n" % (line, opts["--report"])


class InsertBase(Base):
    def setUp(self):
        Base.setUp(self)
        # 작성 도구는 저장소에 설치된 스킬(.claude/skills/doc-writer/runtime) — 브리지가 보는 skills 폴더를 시험 저장소로 바꾼다
        self.old_skills = core.SKILLS_DIR
        self.addCleanup(setattr, core, "SKILLS_DIR", self.old_skills)     # setUp 이 도중에 실패해도 되돌린다
        core.SKILLS_DIR = os.path.join(self.root, ".claude", "skills")
        self.runtime = os.path.join(core.SKILLS_DIR, "doc-writer", "runtime")
        os.makedirs(self.runtime)
        os.makedirs(os.path.join(core.SKILLS_DIR, "doc-writer", "backends", "hwp", "scripts"))
        self.tool = os.path.join(self.runtime, "insert_doc.py")
        for n in ("insert_doc.py", "write_doc.py", "fake_write.py"):
            with open(os.path.join(self.runtime, n), "w") as f:
                f.write("# fake\n")
        with open(os.path.join(core.SKILLS_DIR, "doc-writer", "backends", "hwp", "scripts", "hwpx_api.py"), "w") as f:
            f.write("# fake\n")
        self.spec("output_docs/ins.md", SPEC_OK)
        self.pin_dir = tempfile.mkdtemp(prefix="pin_")
        self.old_pin = core.INSERT_PIN
        self.addCleanup(setattr, core, "INSERT_PIN", self.old_pin)
        core.INSERT_PIN = os.path.join(self.pin_dir, "insert_pin.json")
        self.write_pin()

    def write_pin(self):
        with open(core.INSERT_PIN, "w", encoding="utf-8") as f:
            json.dump({"dirs": core.insert_fingerprint()}, f)

    def tearDown(self):
        core.INSERT_PIN = self.old_pin
        core.SKILLS_DIR = self.old_skills
        shutil.rmtree(self.pin_dir, ignore_errors=True)
        Base.tearDown(self)

    def spec(self, rel, text):
        p = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8", newline="\n") as f:    # Windows 에서도 LF — 명세 해시 비교(spec_sha256)
            f.write(text)
        return rel

    def args(self, **kw):
        a = {"spec": "output_docs/ins.md", "before": "작업의 종료", "out": "output_docs/new.hwpx"}
        a.update(kw)
        return a


class TestHwpxInsert(InsertBase):
    def test_command_and_outputs(self):
        res, rn = self.run_req(req("insert", "reference/form.hwpx", self.args()), FakeInsert())
        self.assertEqual(res["status"], "ok", res)
        cmd = rn.calls[0]
        self.assertEqual(cmd[:2], [PY, os.path.realpath(self.tool)])
        self.assertTrue(cmd[2].replace("\\", "/").endswith("reference/form.hwpx"))
        self.assertIn("--before=작업의 종료", cmd)
        self.assertIn("--timeout=%d" % core.HWPX_COM_TIMEOUT, cmd)
        spec = [c for c in cmd if c.startswith("--spec=")][0][7:]
        self.assertIn(os.path.join("bridge", "work", "%s_spec.md" % RID), spec)   # 검사한 글의 사본(D1-06)
        self.assertEqual(rn.spec_seen, SPEC_OK)
        self.assertFalse(os.path.exists(spec))                                      # 끝나면 지운다
        import hashlib
        self.assertEqual(res["spec_sha256"], hashlib.sha256(SPEC_OK.encode("utf-8")).hexdigest())
        self.assertTrue(any(c.startswith("--report=") and "quarantine" in c and "%s_insert_report.md" % RID in c
                            for c in cmd))
        self.assertTrue(any(c.startswith("--out=") and c.endswith("new.hwpx") for c in cmd))
        self.assertFalse([c for c in cmd if c.startswith(("--force", "--overwrite"))])
        self.assertTrue(res["drm_signature"])
        paths = [o["path"] for o in res["outputs"]]
        self.assertEqual(paths, ["bridge/quarantine/%s_insert_report.md" % RID, "output_docs/new.hwpx"])
        self.assertEqual(res["backend_sha256"], core.tree_sha(os.path.dirname(self.tool)))
        self.assertEqual(rn.timeouts[0], core.HWPX_TIMEOUT_SEC)
        self.assertNotIn("SECRET-BODY", json.dumps(res, ensure_ascii=False))
        self.assertIn("OK —", res["stdout_tail"])

    def test_fail_line_hides_reason(self):
        res, _ = self.run_req(req("insert", "reference/form.hwpx", self.args()), FakeInsert(rc=1))
        self.assertEqual(res["status"], "error")
        # 실패한 실행이 남긴 파일(확인 안 됨)은 output 에 두지 않는다(D1-07)
        self.assertFalse(os.path.exists(os.path.join(self.root, "output_docs", "new.hwpx")))
        self.assertTrue(os.path.exists(os.path.join(self.root, "bridge", "quarantine", "%s_unverified_out.hwpx" % RID)))
        self.assertNotIn("SECRET-BODY", json.dumps(res, ensure_ascii=False))
        self.assertIn("FAIL — 사유는 quarantine 의 보고", res["stdout_tail"])
        self.assertTrue(os.path.isfile(os.path.join(self.root, "bridge", "quarantine", "%s_insert_report.md" % RID)))

    def test_plaintext_result_is_quarantined(self):
        res, _ = self.run_req(req("insert", "reference/form.hwpx", self.args()), FakeInsert(protect=False))
        self.assertEqual(res["status"], "error")
        self.assertFalse(os.path.exists(os.path.join(self.root, "output_docs", "new.hwpx")))
        self.assertTrue(os.path.exists(os.path.join(self.root, "bridge", "quarantine", "%s_plaintext_out.hwpx" % RID)))

    def test_success_without_output_is_error(self):
        res, _ = self.run_req(req("insert", "reference/form.hwpx", self.args()), FakeInsert(make_out=False))
        self.assertEqual(res["status"], "error")

    def test_purge_removes_report(self):
        self.run_req(req("insert", "reference/form.hwpx", self.args()), FakeInsert())
        res, _ = self.run_req(req("purge", None, {"target_id": RID}, rid=RID2))
        self.assertIn("bridge/quarantine/%s_insert_report.md" % RID, res["removed"])

    def test_via_worker(self):
        res, rn = self.via_worker(req("insert", "reference/form.hwpx", self.args()), FakeInsert())
        self.assertEqual(res["status"], "ok", res)


class TestHwpxInsertNegative(InsertBase):
    def test_required_and_unknown(self):
        for k in ("spec", "before", "out"):
            a = self.args()
            del a[k]
            self.rejects(req("insert", "reference/form.hwpx", a), contains="필수")
        for extra in ({"force": True}, {"overwrite": True}, {"report": "x"}, {"timeout": 1}, {"template": "x"}):
            self.rejects(req("insert", "reference/form.hwpx", self.args(**extra)), contains="허용하지 않는 인자")
        self.rejects(req("insert", "reference/form.hwpx", self.args(before="a\nb")), contains="제어문자")
        self.rejects(req("insert", "reference/form.hwpx", self.args(before="가" * 201)), contains="너무 길다")
        self.rejects(req("insert", "reference/doc.xlsx", self.args()), contains="오피스")

    def test_spec_restrictions(self):
        self.spec("reference/s.md", SPEC_OK)
        self.spec("output_docs/s.txt", SPEC_OK)
        self.rejects(req("insert", "reference/form.hwpx", self.args(spec="reference/s.md")), contains="아래 명세만")
        self.rejects(req("insert", "reference/form.hwpx", self.args(spec="output_docs/s.txt")), contains=".md")
        self.rejects(req("insert", "reference/form.hwpx", self.args(spec="output_docs/none.md")), contains="없다")
        self.rejects(req("insert", "reference/form.hwpx", self.args(spec="../x.md")), contains="저장소 밖")
        with open(os.path.join(self.root, "output_docs", "cp.md"), "wb") as f:
            f.write("##### 제목".encode("cp949"))
        self.rejects(req("insert", "reference/form.hwpx", self.args(spec="output_docs/cp.md")), contains="UTF-8")

    def test_figure_source_restrictions(self):
        for src, why in (("../x.hwpx", "저장소 밖"), ("bridge/quarantine/x.hwpx", "입력"), (".git/a.hwpx", "입력"),
                         ("reference/doc.xlsx", "확장자"), ("reference/none.hwpx", "없다")):
            with self.subTest(src=src):
                self.spec("output_docs/f.md", "##### 절\n![캡션](hwpx:%s#1)\n" % src)
                self.rejects(req("insert", "reference/form.hwpx", self.args(spec="output_docs/f.md")), contains=why)
        # 그림 파일 줄(P-053): 저장소 안·허용 확장자·있는 파일만 통과한다.
        with open(os.path.join(self.root, "reference", "shot.png"), "wb") as f:
            f.write(b"\x89PNG")
        self.spec("output_docs/f.md", '##### 절\n1) 단계\n![화면](reference/shot.png "150x42")\n')
        core.validate_request(raw(req("insert", "reference/form.hwpx", self.args(spec="output_docs/f.md"))), RID, self.root)
        with open(os.path.join(self.root, "reference", "concept.wmf"), "wb") as f:   # WMF 벡터 그림도(P-078 SUM 그림 1)
            f.write(b"\x01\x00\x09\x00\x00\x03")
        self.spec("output_docs/f.md", '##### 절\n1) 단계\n![개념](reference/concept.wmf "125.6x82.4")\n')
        core.validate_request(raw(req("insert", "reference/form.hwpx", self.args(spec="output_docs/f.md"))), RID, self.root)
        for path, why in (("../x.png", "저장소 밖"), ("bridge/quarantine/x.png", "입력"), ("reference/doc.xlsx", "확장자"),
                          ("reference/none.png", "없다"), (".git/a.png", "입력")):
            with self.subTest(path=path):
                self.spec("output_docs/f.md", "##### 절\n1) 단계\n![캡션](%s)\n" % path)
                self.rejects(req("insert", "reference/form.hwpx", self.args(spec="output_docs/f.md")), contains=why)
        # 꼴이 틀린 그림 줄은 거절 — '#' 든 경로·앞 빈칸·크기 쉼표·끝 글자·괄호 안 빈칸(검토 D1-06)
        for line in ("![c](hwpx:reference/form.hwpx#1x/other.hwpx#1)", " ![c](hwpx:reference/form.hwpx#1)",
                     '![c](hwpx:reference/form.hwpx#1 "5,5x3")', "![c](hwpx:reference/form.hwpx#1)。",
                     "![c]( hwpx:reference/form.hwpx#1)", "글 ](hwpx:reference/form.hwpx#1)", "![c](img/a#b.png)",
                     '![c](reference/shot.png "1,5x3")', "![c]( reference/shot.png)"):
            with self.subTest(line=line):
                self.spec("output_docs/f.md", "##### 절\n1) 단계\n%s\n" % line)
                self.rejects(req("insert", "reference/form.hwpx", self.args(spec="output_docs/f.md")), contains="꼴")

    def test_out_restrictions(self):
        self.rejects(req("insert", "reference/form.hwpx", self.args(out="reference/x.hwpx")), contains="아래에만")
        self.rejects(req("insert", "reference/form.hwpx", self.args(out="output_docs/x.docx")), contains="확장자")
        self.rejects(req("insert", "reference/form.hwpx", self.args(out="review_docs/plain.hwpx")), contains="이미 있다")
        self.rejects(req("insert", "reference/form.hwpx", self.args(out="reference/form.hwpx")))

    def test_tool_missing(self):
        os.remove(self.tool)
        self.rejects(req("insert", "reference/form.hwpx", self.args()), contains="doc-writer/runtime/insert_doc.py")

    def test_shared_skills_outside_project_keep_explicit_project_root(self):
        """공용 스킬은 프로젝트 밖에서 읽고, 실제 작업 루트는 명시 인자로 전달한다."""
        other = tempfile.mkdtemp(prefix="other_")
        try:
            shutil.copytree(core.SKILLS_DIR, os.path.join(other, ".claude", "skills"))
            core.SKILLS_DIR = os.path.join(other, ".claude", "skills")
            self.write_pin()
            _, plan = core.validate_request(raw(req("insert", "reference/form.hwpx", self.args())), RID, self.root)
            cmd = core.build_command(plan, self.root, PY, self.scripts)["cmd"]
            self.assertEqual(cmd[1], os.path.realpath(os.path.join(core.SKILLS_DIR, "doc-writer/runtime/insert_doc.py")))
            self.assertIn("--project-root=" + os.path.realpath(self.root), cmd)
        finally:
            shutil.rmtree(other, ignore_errors=True)

    def test_tool_pin(self):
        """도구 코드가 배포 때 지문과 다르면 거절(검토 D1-01) — 설치된 작성기·한/글 backend 를 원격으로 고친 뒤 실행 막기."""
        core.validate_request(raw(req("insert", "reference/form.hwpx", self.args())), RID, self.root)
        for rel in (".claude/skills/doc-writer/runtime/insert_doc.py", ".claude/skills/doc-writer/runtime/write_doc.py",
                    ".claude/skills/doc-writer/backends/hwp/scripts/hwpx_api.py"):
            with self.subTest(rel=rel):
                with open(os.path.join(self.root, rel), "a") as f:
                    f.write("# changed\n")
                self.rejects(req("insert", "reference/form.hwpx", self.args()), contains="배포 때와 다르다")
                self.write_pin()
        os.remove(core.INSERT_PIN)
        self.rejects(req("insert", "reference/form.hwpx", self.args()), contains="insert_pin.json")

    def test_rejected_never_calls_runner(self):
        rn = FakeInsert()
        res, _ = self.run_req(req("insert", "reference/form.hwpx", self.args(spec="output_docs/none.md")), rn)
        self.assertEqual(res["status"], "rejected")
        self.assertEqual(rn.calls, [])


class TestHwpxImages(Base):
    """images(P-052, D-062): 문서에 포함된 그림을 output_docs·review_docs 아래 새 폴더에 평문 파일로."""
    def test_command_and_outputs(self):
        def runner(cmd, timeout):
            opts = {c.split("=", 1)[0]: c.split("=", 1)[1] for c in cmd if c.startswith("--") and "=" in c}
            os.makedirs(opts["--out-dir"])
            for n in ("fig01.png", "images.md"):
                with open(os.path.join(opts["--out-dir"], n), "wb") as f:
                    f.write(b"SECRET-BODY")
            with open(opts["--log"], "w", encoding="utf-8") as f:
                f.write("# log\n")
            runner.cmd = cmd
            return 0, "SECRET-BODY 캡션\n그림 2개 · 꺼냄 1 · 건너뜀 1\n만든 파일: x\n"
        res, _ = self.run_req(req("images", "reference/form.hwpx", {"out_dir": "output_docs/img"}), runner)
        self.assertEqual(res["status"], "ok", res)
        self.assertEqual(runner.cmd[:4], [PY, self.scripts["hwpx"], "images", runner.cmd[3]])
        self.assertTrue(any(c.startswith("--out-dir=") and c.endswith("img") for c in runner.cmd))
        self.assertTrue(any(c.startswith("--log=") and "outbox" in c for c in runner.cmd))
        paths = [o["path"] for o in res["outputs"]]
        self.assertIn("output_docs/img/fig01.png", paths)
        self.assertIn("그림 2개 · 꺼냄 1 · 건너뜀 1", res["stdout_tail"])
        self.assertNotIn("SECRET-BODY", json.dumps(res, ensure_ascii=False))

    def test_rejects(self):
        for a, why in (({"out_dir": "reference/img"}, "새 폴더만"), ({"out_dir": "output_docs"}, "새 폴더만"),
                       ({"out_dir": "../img"}, "저장소 밖"), ({}, "필수"), ({"out_dir": "output_docs/img", "md_dir": "x"}, "허용하지")):
            with self.subTest(a=a):
                self.rejects(req("images", "reference/form.hwpx", a), contains=why)
        self.rejects(req("images", "reference/doc.xlsx", {"out_dir": "output_docs/img"}), contains="오피스")
        os.makedirs(os.path.join(self.root, "output_docs", "img"))
        self.rejects(req("images", "reference/form.hwpx", {"out_dir": "output_docs/img"}), contains="이미 있다")


class TestHwpxPdf(Base):
    """pdf(drmHWP P-166): 한/글 문서의 열람용 PDF 사본 — 사용자가 한/글을 켜지 않고 본다. 보호 원본이면 PDF 도 보호본."""
    def setUp(self):
        super().setUp()
        with open(os.path.join(self.root, "output_docs", "doc.hwpx"), "wb") as f:
            f.write(b"BMS DocuRay....")

    def pdf_runner(self, head=b"BMS DocuRay", rc=0):
        def runner(cmd, timeout):
            opts = {c.split("=", 1)[0]: c.split("=", 1)[1] for c in cmd if c.startswith("--") and "=" in c}
            with open(opts["--out"], "wb") as f:
                f.write(head + b"....")
            with open(opts["--log"], "w", encoding="utf-8") as f:
                f.write("# log\n")
            runner.cmd, runner.timeout = cmd, timeout
            return rc, "SECRET-BODY\nPDF x · 선두 DOCURAY · 쪽 3\n"
        return runner

    def test_default_out_next_to_source(self):
        runner = self.pdf_runner()
        res, _ = self.run_req(req("pdf", "output_docs/doc.hwpx", {}), runner)
        self.assertEqual(res["status"], "ok", res)
        self.assertEqual(runner.cmd[:4], [PY, self.scripts["hwpx"], "pdf", runner.cmd[3]])
        self.assertIn("--protection=required", runner.cmd)
        self.assertIn("--timeout=%d" % core.PDF_COM_TIMEOUT, runner.cmd)
        self.assertEqual(runner.timeout, core.PDF_TIMEOUT_SEC)
        self.assertIn("output_docs/doc.pdf", [o["path"] for o in res["outputs"]])
        self.assertTrue(res["drm_signature"])
        self.assertNotIn("SECRET-BODY", json.dumps(res, ensure_ascii=False))

    def test_plaintext_pdf_of_protected_source_is_quarantined(self):
        res, _ = self.run_req(req("pdf", "output_docs/doc.hwpx", {}), self.pdf_runner(b"%PDF-1.7"))
        self.assertEqual(res["status"], "error", res)
        self.assertFalse(os.path.exists(os.path.join(self.root, "output_docs", "doc.pdf")))
        self.assertTrue(any("_plaintext_out.pdf" in o["path"] for o in res["outputs"]))

    def test_plaintext_pdf_allowed_by_request(self):                     # 사용자 지시 P-174 — 평문 열람용 사본을 남긴다
        runner = self.pdf_runner(b"%PDF-1.7")
        res, _ = self.run_req(req("pdf", "output_docs/doc.hwpx", {"plaintext": True}), runner)
        self.assertEqual(res["status"], "ok", res)
        self.assertIn("--allow-plaintext", runner.cmd)
        self.assertTrue(os.path.exists(os.path.join(self.root, "output_docs", "doc.pdf")))
        self.assertTrue(res["plaintext_outputs"])
        self.assertIn("output_docs/doc.pdf", [o["path"] for o in res["outputs"]])
        self.assertFalse(any("_plaintext_out" in o["path"] for o in res["outputs"]))
        res, _ = self.run_req(req("pdf", "output_docs/doc.hwpx", {"plaintext": True, "out": "output_docs/bad.pdf"}, rid=RID2),
                              self.pdf_runner(b"<html>"))             # 평문 허용이어도 PDF 가 아니면 격리
        self.assertEqual(res["status"], "error", res)
        self.assertFalse(os.path.exists(os.path.join(self.root, "output_docs", "bad.pdf")))

    def test_plain_source_pdf(self):
        with open(os.path.join(self.root, "review_docs", "plain.hwpx"), "wb") as f:
            f.write(b"PK\x03\x04....")
        res, _ = self.run_req(req("pdf", "review_docs/plain.hwpx", {"out": "output_docs/plain.pdf"}), self.pdf_runner(b"%PDF-1.7"))
        self.assertEqual(res["status"], "ok", res)
        res, _ = self.run_req(req("pdf", "review_docs/plain.hwpx", {"out": "output_docs/plain2.pdf"}, rid=RID2),
                              self.pdf_runner(b"<html>"))
        self.assertEqual(res["status"], "error", res)
        self.assertTrue(any("_unverified_out.pdf" in o["path"] for o in res["outputs"]))

    def test_rejects(self):
        for a, why in (({"out": "output_docs/x.hwpx"}, "확장자"), ({"out": "reference/x.pdf"}, "아래에만"),
                       ({"out_dir": "output_docs/x"}, "허용하지")):
            with self.subTest(a=a):
                self.rejects(req("pdf", "output_docs/doc.hwpx", a), contains=why)
        self.rejects(req("pdf", "reference/form.hwpx", {}), contains="아래에만")     # 기본 출력 = 원본 옆(reference) → 거절
        self.rejects(req("pdf", "reference/doc.xlsx", {"out": "output_docs/x.pdf"}), contains="오피스")
        with open(os.path.join(self.root, "output_docs", "doc.pdf"), "wb") as f:
            f.write(b"%PDF-")
        self.rejects(req("pdf", "output_docs/doc.hwpx", {}), contains="이미 있다")

    def test_parses_with_hwpx_drm(self):
        hw = os.path.join(core.SKILLS_DIR, "doc-writer", "backends", "hwp", "scripts")
        if not os.path.isfile(os.path.join(hw, "hwpx_drm.py")):
            self.skipTest("doc-writer hwp backend 없음")
        sys.path.insert(0, hw)
        import hwpx_drm
        runner = self.pdf_runner()
        self.run_req(req("pdf", "output_docs/doc.hwpx", {}), runner)
        ns = hwpx_drm.build_parser().parse_args(runner.cmd[2:])
        self.assertEqual((ns.cmd, ns.protection, ns.timeout), ("pdf", "required", core.PDF_COM_TIMEOUT))
        self.assertTrue(ns.out.endswith("doc.pdf"))


class FakePack:
    """figure_pack.py 흉내: --out-dir 에 all·figKK 보호본, --report 보고(캡션 글)를 만든다."""
    def __init__(self, rc=0, plain=(), unverified=()):
        self.calls, self.rc, self.plain, self.unverified = [], rc, set(plain), set(unverified)

    def __call__(self, cmd, timeout):
        self.calls.append(cmd)
        opts = {c.split("=", 1)[0]: c.split("=", 1)[1] for c in cmd if c.startswith("--") and "=" in c}
        os.makedirs(opts["--out-dir"])
        for n in ("all.hwpx", "fig01.hwpx", "fig02.hwpx"):
            name = n.replace(".hwpx", ".unverified.hwpx") if n in self.unverified else n
            with open(os.path.join(opts["--out-dir"], name), "wb") as f:
                f.write((b"PK\x03\x04" if n in self.plain else b"BMS DocuRay") + b"....")
        with open(opts["--report"], "w", encoding="utf-8") as f:
            f.write("# 그림 꾸러미 보고 SECRET-BODY\n")
        line = "OK — %s" % opts["--out-dir"] if self.rc == 0 else "FAIL — 캡션 제목 다름 SECRET-BODY"
        return self.rc, "%s\n보고: %s\n" % (line, opts["--report"])


def cover_cases(case, make):
    """표지 그림 경로 거절 사례 — make(cover_picture 값) → 요청. 거절이면 도구를 부르지 않는다."""
    for rel in ("bridge/quarantine/secret.png", ".git/x.png", "output_docs/x.exe"):
        case.spec(rel, "x")
    for cover, why in (({"file": "bridge/quarantine/secret.png", "size": [10, 10]}, "이 위치의 파일"),
                       ({"file": ".git/x.png", "size": [10, 10]}, "이 위치의 파일"),
                       ({"file": "output_docs/../bridge/quarantine/secret.png", "size": [10, 10]}, "이 위치의 파일"),
                       ({"file": "../x.png", "size": [10, 10]}, "저장소 밖"),
                       ({"file": "output_docs/x.exe", "size": [10, 10]}, "확장자"),
                       ({"file": "output_docs/none.png", "size": [10, 10]}, "파일이 없다"),
                       ({"file": "", "size": [10, 10]}, "경로 글자"), ({"size": [10, 10]}, "경로 글자"),
                       ("output_docs/cover.png", "{file, size}"), ([], "{file, size}")):
        with case.subTest(cover=cover):
            case.rejects(make(cover), contains=why)


class FakeMerge:
    """merge_doc.py 흉내: --report 보고(제목 글자)와 --out 보호본을 만들고 결과 줄을 낸다."""
    def __init__(self, protect=True, rc=0):
        self.calls, self.protect, self.rc, self.timeouts = [], protect, rc, []

    def __call__(self, cmd, timeout):
        self.calls.append(cmd)
        self.timeouts.append(timeout)
        opts = {c.split("=", 1)[0]: c.split("=", 1)[1] for c in cmd if c.startswith("--") and "=" in c}
        with open(opts["--report"], "w", encoding="utf-8") as f:
            f.write("# 합치기 보고 SECRET-BODY\n")
        self.parts_seen = open(opts["--parts"], encoding="utf-8").read() if os.path.isfile(opts["--parts"]) else None
        if self.rc in (0, 1):
            with open(opts["--out"], "wb") as f:
                f.write((b"BMS DocuRay" if self.protect else b"PK\x03\x04") + b"....")
        line = "OK — %s" % opts["--out"] if self.rc == 0 else "FAIL — 루트 문단이 기대와 다르다 SECRET-BODY"
        return self.rc, "부분 SECRET-BODY: 루트 1~2\n%s\n보고: %s\n" % (line, opts["--report"])


class TestHwpxMerge(InsertBase):
    """merge(drmHWP D-120): 통합본 + 부분 목록(.json) → 새 파일. 부분 문서 경로·목록 위치·도구 지문을 본다."""
    def setUp(self):
        InsertBase.setUp(self)
        self.mtool = os.path.join(self.runtime, "merge_doc.py")
        with open(self.mtool, "w") as f:
            f.write("# fake\n")
        self.write_pin()
        self.part("output_docs/parts/D5.hwpx")
        self.parts_text = json.dumps({"parts": [{"file": "output_docs/parts/D5.hwpx",
                                                 "start": {"text": "가 SW", "level": 2}, "end": None}]})
        self.spec("output_docs/parts/merge.json", self.parts_text)

    def part(self, rel, drm=True):
        p = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write((b"BMS DocuRay" if drm else b"PK\x03\x04") + b"....")
        return rel

    def margs(self, **kw):
        a = {"parts": "output_docs/parts/merge.json", "out": "output_docs/merged.hwpx"}
        a.update(kw)
        return a

    def test_command_and_outputs(self):
        res, rn = self.run_req(req("merge", "reference/form.hwpx", self.margs()), FakeMerge())
        self.assertEqual(res["status"], "ok", res)
        cmd = rn.calls[0]
        self.assertEqual(cmd[:2], [PY, os.path.realpath(self.mtool)])
        parts = [c for c in cmd if c.startswith("--parts=")][0][8:]
        self.assertIn(os.path.join("bridge", "work", "%s_parts.json" % RID), parts)    # 검사한 목록의 사본
        self.assertEqual(rn.parts_seen, self.parts_text)
        self.assertFalse(os.path.exists(parts))
        self.assertIn("--timeout=%d" % core.MERGE_COM_TIMEOUT, cmd)
        self.assertEqual(rn.timeouts[0], core.MERGE_TIMEOUT_SEC)
        paths = [o["path"] for o in res["outputs"]]
        self.assertEqual(paths, ["bridge/quarantine/%s_merge_report.md" % RID, "output_docs/merged.hwpx"])
        self.assertTrue(res["drm_signature"])
        self.assertTrue(res["protection_required"])                                    # 부분 문서가 보호본
        import hashlib
        self.assertEqual(res["parts_sha256"], hashlib.sha256(self.parts_text.encode("utf-8")).hexdigest())
        self.assertNotIn("SECRET-BODY", json.dumps(res, ensure_ascii=False))

    def test_fail_and_plaintext(self):
        res, _ = self.run_req(req("merge", "reference/form.hwpx", self.margs()), FakeMerge(rc=1))
        self.assertEqual(res["status"], "error")
        self.assertFalse(os.path.exists(os.path.join(self.root, "output_docs", "merged.hwpx")))
        res, _ = self.run_req(req("merge", "reference/form.hwpx", self.margs(out="output_docs/m2.hwpx")),
                              FakeMerge(protect=False))
        self.assertEqual(res["status"], "error")
        self.assertFalse(os.path.exists(os.path.join(self.root, "output_docs", "m2.hwpx")))

    def test_restrictions(self):
        for k in ("parts", "out"):
            a = self.margs()
            del a[k]
            self.rejects(req("merge", "reference/form.hwpx", a), contains="필수")
        self.spec("reference/m.json", self.parts_text)
        self.rejects(req("merge", "reference/form.hwpx", self.margs(parts="reference/m.json")), contains="아래 목록만")
        self.spec("output_docs/m.txt", self.parts_text)
        self.rejects(req("merge", "reference/form.hwpx", self.margs(parts="output_docs/m.txt")), contains=".json")
        self.spec("output_docs/bad.json", "{")
        self.rejects(req("merge", "reference/form.hwpx", self.margs(parts="output_docs/bad.json")), contains="읽지 못했다")
        for f, msg in (("../x.hwpx", "저장소 밖"), ("output_docs/parts/x.hwp", ".hwpx"), ("output_docs/none.hwpx", "없다")):
            self.spec("output_docs/p.json", json.dumps({"parts": [{"file": f}]}))
            self.rejects(req("merge", "reference/form.hwpx", self.margs(parts="output_docs/p.json")), contains=msg)
        os.makedirs(os.path.join(self.root, "bridge", "x"), exist_ok=True)
        self.part("bridge/x/p.hwpx")
        self.spec("output_docs/p.json", json.dumps({"parts": [{"file": "bridge/x/p.hwpx"}]}))
        self.rejects(req("merge", "reference/form.hwpx", self.margs(parts="output_docs/p.json")))

    def test_cover_picture_path(self):
        """부분 목록의 표지 그림 경로 — 저장소 안·bridge/·.git 밖의 있는 그림만(본문 그림과 같은 자리 규칙, P-190)."""
        def listing(cover):
            self.spec("output_docs/p.json", json.dumps(dict(json.loads(self.parts_text), cover_picture=cover)))
            return req("merge", "reference/form.hwpx", self.margs(parts="output_docs/p.json"))
        cover_cases(self, listing)
        self.spec("output_docs/cover.png", "png")
        res, rn = self.run_req(listing({"file": "output_docs/cover.png", "size": [10, 10]}), FakeMerge())
        self.assertEqual(res["status"], "ok", res)

    def test_tool_pin(self):
        with open(self.mtool, "a") as f:
            f.write("# changed\n")
        self.rejects(req("merge", "reference/form.hwpx", self.margs()), contains="지문")

class FakeFront:
    """front_doc.py 흉내: --report 보고(목차 항목 글자)와 --out 결과를 만들고 결과 줄을 낸다."""
    def __init__(self, protect=True, rc=0):
        self.calls, self.protect, self.rc, self.timeouts = [], protect, rc, []

    def __call__(self, cmd, timeout):
        self.calls.append(cmd)
        self.timeouts.append(timeout)
        opts = {c.split("=", 1)[0]: c.split("=", 1)[1] for c in cmd if c.startswith("--") and "=" in c}
        with open(opts["--report"], "w", encoding="utf-8") as f:
            f.write("# 앞부분 보고 SECRET-BODY\n")
        if self.rc in (0, 1):
            with open(opts["--out"], "wb") as f:
                f.write((b"BMS DocuRay" if self.protect else b"PK\x03\x04") + b"....")
        line = "OK — %s" % opts["--out"] if self.rc == 0 else "FAIL — 목차 항목이 본문 제목과 다르다 SECRET-BODY"
        return self.rc, "1.1. 적용범위 SECRET-BODY\n%s\n보고: %s\n" % (line, opts["--report"])


class TestHwpxFront(InsertBase):
    """front(drmHWP P-132 front_doc): 이미 쓴 문서 → 표지 그림·목차 3종을 채운 새 파일. 표지 출처 경로·도구 지문을 본다."""
    def setUp(self):
        InsertBase.setUp(self)
        self.ftool = os.path.join(self.runtime, "front_doc.py")
        with open(self.ftool, "w") as f:
            f.write("# fake\n")
        self.write_pin()
        self.doc("output_docs/cover/표지.hwpx")

    def doc(self, rel, drm=True):
        p = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write((b"BMS DocuRay" if drm else b"PK\x03\x04") + b"....")
        return rel

    def fargs(self, **kw):
        a = {"out": "output_docs/front.hwpx", "cover": "output_docs/cover/표지.hwpx"}
        a.update(kw)
        return a

    def test_command_and_outputs(self):
        res, rn = self.run_req(req("front", "reference/form.hwpx", self.fargs()), FakeFront())
        self.assertEqual(res["status"], "ok", res)
        cmd = rn.calls[0]
        self.assertEqual(cmd[:3], [PY, os.path.realpath(self.ftool),
                                   os.path.realpath(os.path.join(self.root, "reference", "form.hwpx"))])
        self.assertIn("--cover=" + os.path.realpath(os.path.join(self.root, "output_docs", "cover", "표지.hwpx")), cmd)
        self.assertIn("--timeout=%d" % core.FRONT_COM_TIMEOUT, cmd)
        self.assertIn("--protection=required", cmd)                                    # 표지 출처가 보호본
        self.assertNotIn("--no-toc", cmd)
        self.assertEqual(rn.timeouts[0], core.FRONT_TIMEOUT_SEC)
        paths = [o["path"] for o in res["outputs"]]
        self.assertEqual(paths, ["bridge/quarantine/%s_front_report.md" % RID, "output_docs/front.hwpx"])
        self.assertTrue(res["drm_signature"])
        self.assertTrue(res["protection_required"])
        self.assertNotIn("SECRET-BODY", json.dumps(res, ensure_ascii=False))

    def test_toc_only_and_cover_only(self):
        res, rn = self.run_req(req("front", "reference/form.hwpx", {"out": "output_docs/f1.hwpx"}), FakeFront())
        self.assertEqual(res["status"], "ok", res)
        self.assertFalse([c for c in rn.calls[0] if c.startswith("--cover")])
        res, rn = self.run_req(req("front", "reference/form.hwpx", self.fargs(out="output_docs/f2.hwpx", no_toc=True)),
                               FakeFront())
        self.assertEqual(res["status"], "ok", res)
        self.assertIn("--no-toc", rn.calls[0])

    def test_fail_and_plaintext(self):
        res, _ = self.run_req(req("front", "reference/form.hwpx", self.fargs()), FakeFront(rc=1))
        self.assertEqual(res["status"], "error")
        self.assertFalse(os.path.exists(os.path.join(self.root, "output_docs", "front.hwpx")))
        res, _ = self.run_req(req("front", "reference/form.hwpx", self.fargs(out="output_docs/f3.hwpx")),
                              FakeFront(protect=False))
        self.assertEqual(res["status"], "error")                                       # 보호가 필요한데 평문
        self.assertFalse(os.path.exists(os.path.join(self.root, "output_docs", "f3.hwpx")))

    def test_restrictions(self):
        a = self.fargs()
        del a["out"]
        self.rejects(req("front", "reference/form.hwpx", a), contains="필수")
        self.rejects(req("front", "reference/form.hwpx", {"out": "output_docs/f.hwpx", "no_toc": True}), contains="할 일")
        for cov, msg in (("../x.hwpx", "저장소 밖"), ("output_docs/cover/x.hwp", ".hwpx"), ("output_docs/none.hwpx", "없다"),
                         ("reference/form.hwpx", "같은 파일")):
            self.rejects(req("front", "reference/form.hwpx", self.fargs(cover=cov)), contains=msg)
        os.makedirs(os.path.join(self.root, "bridge", "x"), exist_ok=True)
        self.doc("bridge/x/c.hwpx")
        self.rejects(req("front", "reference/form.hwpx", self.fargs(cover="bridge/x/c.hwpx")))
        self.rejects(req("front", "reference/form.hwpx", self.fargs(out="reference/f.hwpx")))
        self.rejects(req("front", "reference/form.hwpx", self.fargs(bogus=1)), contains="허용하지 않는 인자")

    def test_tool_pin(self):
        with open(self.ftool, "a") as f:
            f.write("# changed\n")
        self.rejects(req("front", "reference/form.hwpx", self.fargs()), contains="지문")



class TestHwpxFigpack(InsertBase):
    def setUp(self):
        InsertBase.setUp(self)
        with open(os.path.join(self.runtime, "figure_pack.py"), "w") as f:
            f.write("# fake\n")
        self.write_pin()

    def test_command_and_outputs(self):
        res, rn = self.run_req(req("figpack", "reference/form.hwpx", {"out_dir": "output_docs/pack", "only": "1,2"}),
                               FakePack())
        self.assertEqual(res["status"], "ok", res)
        cmd = rn.calls[0]
        self.assertTrue(cmd[1].endswith("figure_pack.py"))
        self.assertIn("--only=1,2", cmd)
        self.assertTrue(any(c.startswith("--out-dir=") and c.endswith("pack") for c in cmd))
        self.assertTrue(any(c.startswith("--report=") and "%s_pack_report.md" % RID in c for c in cmd))
        paths = [o["path"] for o in res["outputs"]]
        self.assertIn("output_docs/pack/fig02.hwpx", paths)
        self.assertIn("bridge/quarantine/%s_pack_report.md" % RID, paths)
        self.assertNotIn("SECRET-BODY", json.dumps(res, ensure_ascii=False))
        self.assertTrue(res["drm_signature"])

    def test_plaintext_and_unverified_quarantined(self):
        res, _ = self.run_req(req("figpack", "reference/form.hwpx", {"out_dir": "output_docs/pack"}),
                              FakePack(rc=1, plain={"fig01.hwpx"}, unverified={"fig02.hwpx"}))
        self.assertEqual(res["status"], "error")
        left = sorted(os.listdir(os.path.join(self.root, "output_docs", "pack")))
        self.assertEqual(left, ["all.hwpx"])
        q = os.listdir(os.path.join(self.root, "bridge", "quarantine"))
        self.assertTrue(any(n.endswith("fig01.hwpx") for n in q) and any(n.endswith("fig02.unverified.hwpx") for n in q), q)
        self.assertFalse(res["drm_signature"])
        self.assertNotIn("SECRET-BODY", json.dumps(res, ensure_ascii=False))

    def test_rejects(self):
        for a, why in (({"out_dir": "reference/pack"}, "새 폴더만"), ({"out_dir": "output_docs"}, "새 폴더만"),
                       ({"out_dir": "output_docs/x/y"}, "부모"), ({"out_dir": "../pack"}, "저장소 밖"),
                       ({"out_dir": "output_docs/pack", "only": "1;2"}, "only"),
                       ({"out_dir": "output_docs/pack", "only": "1, 2"}, "only"), ({}, "필수"),
                       ({"out_dir": "output_docs/pack", "force": True}, "허용하지 않는")):
            with self.subTest(a=a):
                self.rejects(req("figpack", "reference/form.hwpx", a), contains=why)
        os.makedirs(os.path.join(self.root, "output_docs", "pack"))
        self.rejects(req("figpack", "reference/form.hwpx", {"out_dir": "output_docs/pack"}), contains="이미 있다")

    def test_pin(self):
        with open(os.path.join(self.runtime, "figure_pack.py"), "a") as f:
            f.write("# changed\n")
        self.rejects(req("figpack", "reference/form.hwpx", {"out_dir": "output_docs/pack"}), contains="배포 때와 다르다")
        os.remove(os.path.join(self.runtime, "figure_pack.py"))
        self.write_pin()
        self.rejects(req("figpack", "reference/form.hwpx", {"out_dir": "output_docs/pack"}), contains="figure_pack.py")


REAL_INSERT = os.path.abspath(os.path.join(HERE, "..", "..", "doc-writer", "runtime", "insert_doc.py"))


class TestRealInsertCli(InsertBase):
    """브리지 insert 명령줄을 정본 또는 설치된 작성기의 실제 파서로 확인한다."""
    def test_parses(self):
        if not os.path.isfile(REAL_INSERT):
            self.skipTest("doc-writer/runtime/insert_doc.py 가 없다")
        sys.path.insert(0, os.path.dirname(REAL_INSERT))
        try:
            import insert_doc
        except Exception as e:                      # noqa: BLE001 — 환경 문제
            self.skipTest("insert_doc 을 가져올 수 없다: %s" % e)
        finally:
            sys.path.remove(os.path.dirname(REAL_INSERT))
        res, rn = self.run_req(req("insert", "reference/form.hwpx", self.args()), FakeInsert())
        ns = insert_doc.build_parser().parse_args(rn.calls[0][2:])
        self.assertEqual(ns.before, "작업의 종료")
        self.assertEqual(ns.timeout, core.HWPX_COM_TIMEOUT)
        self.assertTrue(ns.out.endswith("new.hwpx") and ns.spec.endswith("%s_spec.md" % RID) and ns.report.endswith(".md"))


class TestRealFigpackCli(TestHwpxFigpack):
    """브리지 figpack 명령줄을 정본 또는 설치된 작성기의 실제 파서로 확인한다."""
    def test_parses(self):
        real = os.path.join(os.path.dirname(REAL_INSERT), "figure_pack.py")
        if not os.path.isfile(real):
            self.skipTest("doc-writer/runtime/figure_pack.py 가 없다")
        sys.path.insert(0, os.path.dirname(real))
        try:
            import figure_pack
        except Exception as e:                      # noqa: BLE001 — 환경 문제
            self.skipTest("figure_pack 을 가져올 수 없다: %s" % e)
        finally:
            sys.path.remove(os.path.dirname(real))
        res, rn = self.run_req(req("figpack", "reference/form.hwpx", {"out_dir": "output_docs/pack", "only": "2"}),
                               FakePack())
        ns = figure_pack.build_parser().parse_args(rn.calls[0][2:])
        self.assertEqual((ns.only, ns.timeout), ("2", core.HWPX_COM_TIMEOUT))
        self.assertTrue(ns.out_dir.endswith("pack") and ns.report.endswith("_pack_report.md"))


REAL_HWPX_SCRIPTS = os.path.abspath(os.path.join(HERE, "..", "..", "doc-writer", "backends", "hwp", "scripts"))


class TestRealCli(Base):
    """브리지가 만드는 명령줄이 실제 hwpx_drm.py 의 인자 파서에 받아들여지는지 (옵션 이름 오타를 가짜 실행기는 못 잡는다).
    한/글은 열지 않는다 — 파서만 쓴다. 배포 사본이 없거나 가져올 수 없으면 건너뛴다."""
    def setUp(self):
        Base.setUp(self)
        if not os.path.isfile(os.path.join(REAL_HWPX_SCRIPTS, "hwpx_drm.py")):
            self.skipTest("hwpx-drm 배포 사본이 없다")
        sys.path.insert(0, REAL_HWPX_SCRIPTS)
        try:
            import hwpx_drm
        except Exception as e:                      # pywin32 등 환경 문제
            sys.path.remove(REAL_HWPX_SCRIPTS)
            self.skipTest("hwpx_drm 을 가져올 수 없다: %s" % e)
        self.parser = hwpx_drm.build_parser()
        self.scripts["hwpx"] = os.path.join(REAL_HWPX_SCRIPTS, "hwpx_drm.py")

    def tearDown(self):
        if REAL_HWPX_SCRIPTS in sys.path:
            sys.path.remove(REAL_HWPX_SCRIPTS)
        Base.tearDown(self)

    def test_split_patterns_same_as_hwpx_drm(self):
        """브리지 선행조건의 검색어 나누기 = hwpx_drm.py search 의 나누기(P-052, 다르면 찾은 키와 바꿀 키가 어긋난다)."""
        import hwpx_drm
        if not hasattr(hwpx_drm, "split_patterns"):
            self.skipTest("배포된 hwpx-drm 이 '\\,' 이전 판이다")
        for text in ("a,b", "가\\, 나,다", "x\\\\,y", "C:\\p\\a,b", " , a ,", "끝\\", "\\\\\\,", ",,", "a\\,b\\,c,d"):
            self.assertEqual(core.split_patterns(text), hwpx_drm.split_patterns(text), text)

    def test_every_op_parses(self):
        sid = self.do_search("a", rid="261016_129999_ffff")
        cases = [("inspect", None), ("outline", None), ("fields", None), ("verify", None),
                 ("tables", {"table": "s0.t3"}), ("search", {"pattern": "-헬기,Heli"}),
                 ("fill", {"map": {"a": "b"}, "out": "output_docs/a.hwpx"}),
                 ("replace", {"map": {"a": "c"}, "search_id": sid, "out": "output_docs/b.hwpx"}),
                 ("images", {"out_dir": "output_docs/img"})]
        for i, (op, a) in enumerate(cases):
            if op == "images" and "images" not in self.parser._subparsers._group_actions[0].choices:
                continue                                  # 배포된 hwpx-drm 이 images 이전 판(원본 저장소)
            res, rn = self.run_req(req(op, "reference/form.hwpx", a, rid="261016_1300%02d_aa%02x" % (i, i)))
            self.assertTrue(rn.calls, (op, res))
            ns = self.parser.parse_args(rn.calls[0][2:])
            self.assertEqual(ns.cmd, op)
            self.assertEqual(ns.timeout, core.HWPX_COM_TIMEOUT)
            if op in ("fill", "replace"):
                self.assertFalse(ns.force or ns.overwrite)
            if op == "images":
                self.assertTrue(ns.out_dir.endswith("img"))
            if op in ("inspect", "outline", "fields", "tables", "search", "fill", "replace"):
                self.assertFalse(getattr(ns, "json", False))
            self.assertFalse(ns.allow_running)


class TestBeater(Base):
    """긴 요청을 처리하는 동안에도 하트비트 seq 가 올라가야 클라이언트가 워커를 살아 있다고 본다."""
    def test_heartbeat_advances_while_busy(self):
        import bridge_client as client
        b = worker.Beater(self.root, "auto", interval=0.05)
        b.start()
        try:
            hb = os.path.join(self.root, "bridge", "worker_alive.json")
            first = json.load(open(hb, encoding="utf-8"))["seq"]
            time.sleep(0.4)                               # 메인 스레드가 '요청 처리 중'인 척 막혀 있다
            later = json.load(open(hb, encoding="utf-8"))["seq"]
            self.assertGreater(later, first + 2)
            alive, _ = client.worker_alive(self.root, wait=0.1)
            self.assertTrue(alive)
        finally:
            b.stop()

    def test_stop_stops_beating(self):
        b = worker.Beater(self.root, "auto", interval=0.05)
        b.start()
        b.stop()
        hb = os.path.join(self.root, "bridge", "worker_alive.json")
        seq = json.load(open(hb, encoding="utf-8"))["seq"]
        time.sleep(0.2)
        self.assertEqual(json.load(open(hb, encoding="utf-8"))["seq"], seq)

    def test_main_once_removes_heartbeat(self):
        self.assertEqual(worker.main(["--root", self.root, "--once", "--poll", "0.1"]), 0)
        self.assertFalse(os.path.exists(os.path.join(self.root, "bridge", "worker_alive.json")))


class TestHwpxMutations(unittest.TestCase):
    """통제를 일부러 무력화하면 대응 시험이 실패해야 한다."""
    def run_case(self, case_cls, name):
        suite = unittest.TestSuite([case_cls(name)])
        return unittest.TextTestRunner(stream=open(os.devnull, "w", encoding="utf-8"), verbosity=0).run(suite).wasSuccessful()

    def mutate(self, attr, new, case_cls, name):
        old = getattr(core, attr)
        self.assertTrue(self.run_case(case_cls, name), "변이 전에는 통과해야 한다: " + name)
        setattr(core, attr, new)
        try:
            self.assertFalse(self.run_case(case_cls, name), "통제 %s 를 끄면 %s 가 실패해야 한다" % (attr, name))
        finally:
            setattr(core, attr, old)

    def test_M10_search_precondition(self):
        self.mutate("check_search_precondition", lambda *a: None, TestHwpxNegative, "test_replace_requires_search")
        self.mutate("check_search_precondition", lambda *a: None, TestHwpxNegative, "test_replace_precondition_details")

    def test_M11_plaintext_quarantine(self):
        self.mutate("drm_signature", lambda p: True, TestHwpxNormal, "test_plaintext_result_is_quarantined")

    def test_M12_stdout_filter(self):
        self.mutate("safe_tail_hwpx", lambda t, op=None: t, TestHwpxNormal, "test_stdout_tail_has_status_only")

    def test_M13_extension_check(self):
        self.mutate("HWPX_EXT", {".hwpx", ".hwp", ".txt"}, TestHwpxNegative, "test_extension_and_paths")

    def test_M14_out_extension(self):
        self.mutate("HWPX_OUT_EXT", {".hwpx", ".xlsx"}, TestHwpxNegative, "test_out_restrictions")

    def test_M15_dangerous_args_exposed(self):
        old = dict(core.HWPX_ARGS["fill"])
        self.assertTrue(self.run_case(TestHwpxNegative, "test_unknown_and_dangerous_args"))
        core.HWPX_ARGS["fill"] = dict(old, force=("bool",), overwrite=("bool",))
        try:
            self.assertFalse(self.run_case(TestHwpxNegative, "test_unknown_and_dangerous_args"))
        finally:
            core.HWPX_ARGS["fill"] = old

    def test_M16_backend_routing(self):
        """오피스 연산이 한/글 문서에 통하게 만들면 시험이 잡아야 한다."""
        self.mutate("OFFICE_OPS", core.OFFICE_OPS + core.HWPX_OPS, TestHwpxNegative, "test_ops_do_not_cross_backends")

    def test_M17_blocked_dirs(self):
        self.mutate("BLOCKED_SRC_DIRS", (), TestHwpxNegative, "test_extension_and_paths")

    def test_M19_insert_checks(self):
        """insert 명세 검사(위치·확장자·그림 출처)를 끄면 음성 시험이 잡아야 한다(P-052)."""
        def loose(root, spec):
            return (os.path.realpath(os.path.join(root, spec)), os.path.realpath(os.path.join(root, *core.INSERT_SCRIPT)))
        self.mutate("check_insert", loose, TestHwpxInsertNegative, "test_spec_restrictions")
        self.mutate("check_insert", loose, TestHwpxInsertNegative, "test_figure_source_restrictions")
        self.mutate("check_insert", loose, TestHwpxInsertNegative, "test_tool_missing")

    def test_M20_insert_figure_sources(self):
        import re
        self.mutate("INSERT_FIG_LINE", re.compile(r".*\(hwpx:(.+)#"), TestHwpxInsertNegative, "test_figure_source_restrictions")

    def test_M24_insert_pin(self):
        self.mutate("insert_fingerprint", lambda skills=None: {}, TestHwpxInsertNegative, "test_tool_pin")   # 지문이 코드를 안 보면

    def test_M21_insert_fail_reason_hidden(self):
        self.mutate("STATUS_PREFIX_INSERT", core.STATUS_PREFIX_INSERT + ("FAIL",), TestHwpxInsert,
                    "test_fail_line_hides_reason")

    def test_M22_insert_spec_ext(self):
        self.mutate("SPEC_EXT", {".md", ".txt"}, TestHwpxInsertNegative, "test_spec_restrictions")

    def test_M23_insert_plaintext_quarantine(self):
        self.mutate("drm_signature", lambda p: True, TestHwpxInsert, "test_plaintext_result_is_quarantined")

    def test_M25_escaped_comma(self):
        """'\\,' 를 쉼표 그대로 나누게 되돌리면 쉼표 든 키의 replace 시험이 잡아야 한다(P-052)."""
        self.mutate("split_patterns", lambda s: [x.strip() for x in s.split(",") if x.strip()], TestHwpxNegative,
                    "test_replace_key_with_comma")

    def test_M26_figpack_quarantine(self):
        self.mutate("drm_signature", lambda p: True, TestHwpxFigpack, "test_plaintext_and_unverified_quarantined")

    def test_M27_figpack_out_dir(self):
        self.mutate("check_out_dir", lambda root, d: os.path.realpath(os.path.join(root, d)), TestHwpxFigpack, "test_rejects")

    def test_M28_images_out_dir(self):
        self.mutate("check_out_dir", lambda root, d: os.path.realpath(os.path.join(root, d)), TestHwpxImages, "test_rejects")

    def test_M29_insert_image_files(self):
        import re
        self.mutate("INSERT_IMG_LINE", re.compile(r"^!\[[^\]]*\]\((.+)\)"), TestHwpxInsertNegative,
                    "test_figure_source_restrictions")
        self.mutate("IMG_EXT", {".png", ".xlsx"}, TestHwpxInsertNegative, "test_figure_source_restrictions")

    def test_M18_md_dir_per_request(self):
        """읽기 결과 폴더가 요청마다 달라야 한다(같으면 같은 이름의 .md 가 서로 덮어쓴다)."""
        src = open(os.path.join(HERE, "..", "scripts", "bridge_core.py"), encoding="utf-8").read()
        self.assertIn('"%s_md" % rid', src)
        import types
        mutated = src.replace('"%s_md" % rid', '"shared_md"')
        ns = {"__name__": "mut_core2"}
        exec(compile(mutated, "mut_core2", "exec"), ns)
        mod = types.SimpleNamespace(**ns)

        class T(TestHwpxNormal):
            def run_req(self, r, runner=None, confirm=None):
                runner = runner or FakeHwpx()
                return mod.handle_request(self.root, raw(r), r["id"], PY, self.scripts, runner, confirm), runner
        self.assertFalse(self.run_case(T, "test_inspect_command"))


if __name__ == "__main__":
    unittest.main(verbosity=2)


WRITE_SPEC = '''# 시험 문서 명세

```json
{"template": "output_docs/templates/t.hwpx", "out": "output_docs/W/W.hwpx", "table_style": "output_docs/W/ts.json",
 "keys": {"{{과제명}}": "과제"}}
```

# 개요
본문 SECRET-BODY
![그림 하나](output_docs/W/fig.png "80x40")
'''


class FakeWrite:
    """fake_write.py·write_doc.py 흉내: 게이트는 결과 JSON, 쓰기는 out·보고·결과 md(출력 옆)를 만든다."""
    def __init__(self, rc=0, protect=True, gate_fail=(), modeled=False, make_out=True):
        self.calls, self.rc, self.protect, self.gate_fail, self.modeled, self.make_out = [], rc, protect, set(gate_fail), modeled, make_out

    def __call__(self, cmd, timeout):
        self.calls.append((cmd, timeout))
        if cmd[1].endswith("fake_write.py"):
            checks = {"spec": {"template_modeled": self.modeled},
                      "pictures=True": {"ok": True, "numbers_in_order": "pictures=True.numbers_in_order" not in self.gate_fail},
                      "pictures=False": {"ok": True}, "newnum_ignored": {"fail_closed": True}}
            with open(cmd[3], "w", encoding="utf-8") as f:
                json.dump({"tool": core.FAKE_MARK, "all_ok": False, "checks": checks, "text": "SECRET-BODY"}, f)
            return 1, "SECRET-BODY\n"
        spec = open(cmd[2], encoding="utf-8").read()
        head = json.loads(spec.split("```json", 1)[1].split("```", 1)[0])
        root = cmd[2].split(os.sep + "bridge" + os.sep)[0]
        out = os.path.join(root, *head["out"].split("/"))
        with open(os.path.splitext(out)[0] + ".write_report.md", "w", encoding="utf-8") as f:
            f.write("# 문서 작성 보고 SECRET-BODY\n")
        if self.make_out and self.rc in (0, 1):
            with open(out, "wb") as f:
                f.write((b"BMS DocuRay" if self.protect else b"PK\x03\x04") + b"....")
            os.makedirs(os.path.join(os.path.dirname(out), "md"), exist_ok=True)
            with open(os.path.join(os.path.dirname(out), "md", "W.md"), "w", encoding="utf-8") as f:
                f.write("SECRET-BODY\n")
        line = "OK — %s" % head["out"] if self.rc == 0 else "FAIL — 대조 SECRET-BODY"
        return self.rc, "SECRET-BODY 진행\n%s\n보고: output_docs/W/W.write_report.md\n" % line


class TestHwpxWrite(InsertBase):
    """write(v1.3): 내용 명세 → 가짜 쓰기 게이트 → write_doc. 보고·결과 md 는 quarantine 으로."""
    def setUp(self):
        InsertBase.setUp(self)
        os.makedirs(os.path.join(self.root, "output_docs", "templates"))
        os.makedirs(os.path.join(self.root, "output_docs", "W"))
        with open(os.path.join(self.root, "output_docs", "templates", "t.hwpx"), "wb") as f:
            f.write(b"BMS DocuRay....")
        with open(os.path.join(self.root, "output_docs", "W", "ts.json"), "w") as f:
            f.write("{}")
        self.spec("output_docs/W/W_spec.md", WRITE_SPEC)

    def wreq(self, args=None, path="output_docs/W/W_spec.md"):
        return req("write", path, args or {})

    def test_gate_then_write(self):
        res, rn = self.run_req(self.wreq(), FakeWrite())
        self.assertEqual(res["status"], "ok", res)
        (gate, gt), (cmd, wt) = rn.calls
        self.assertTrue(gate[1].endswith(os.path.join("runtime", "fake_write.py")) and "--dummy" in gate)
        self.assertIn("--project-root=" + os.path.realpath(self.root), gate)
        self.assertIn("--project-root=" + os.path.realpath(self.root), cmd)
        self.assertEqual(gt, core.FAKE_TIMEOUT_SEC)
        self.assertTrue(cmd[1].endswith(os.path.join("runtime", "write_doc.py")))
        self.assertEqual(wt, core.WRITE_TIMEOUT_SEC)
        self.assertIn("--timeout=%d" % core.WRITE_COM_TIMEOUT, cmd)
        self.assertIn("--protection=required", cmd)             # 보호 템플릿 → 보호 저장 필수
        self.assertEqual(gate[2], cmd[2])
        self.assertTrue(cmd[2].endswith("%s_spec.md" % RID) and os.sep + "work" + os.sep in cmd[2])
        self.assertFalse(os.path.exists(cmd[2]))                # 명세 사본은 지운다
        paths = [o["path"] for o in res["outputs"]]
        self.assertIn("output_docs/W/W.hwpx", paths)
        for n in ("%s_write_report.md", "%s_write.md", "%s_fake.json"):
            self.assertIn("bridge/quarantine/" + n % RID, paths)
        self.assertFalse(os.path.exists(os.path.join(self.root, "output_docs", "W", "W.write_report.md")))
        self.assertFalse(os.path.exists(os.path.join(self.root, "output_docs", "W", "md", "W.md")))
        self.assertTrue(res["drm_signature"] and res["protection_required"])
        self.assertEqual(res["gate"], {"exit_code": 1, "ok": True, "failed": [], "template_modeled": False})
        self.assertIn("spec_sha256", res)
        self.assertNotIn("SECRET-BODY", json.dumps(res, ensure_ascii=False))

    def test_gate_failure_never_starts_hwp(self):
        rn = FakeWrite(gate_fail={"pictures=True.numbers_in_order"})
        res, _ = self.run_req(self.wreq(), rn)
        self.assertEqual(res["status"], "error")
        self.assertEqual(len(rn.calls), 1)
        self.assertEqual(res["gate"]["failed"], ["pictures=True.numbers_in_order"])
        self.assertFalse(os.path.exists(os.path.join(self.root, "output_docs", "W", "W.hwpx")))
        self.assertEqual([o["path"] for o in res["outputs"]], ["bridge/quarantine/%s_fake.json" % RID])

    def test_gate_without_result_fails(self):
        def no_json(cmd, timeout):
            return 2, "명세 오류"
        res, _ = self.run_req(self.wreq(), no_json)
        self.assertEqual(res["status"], "error")
        self.assertFalse(res["gate"]["ok"])

    def test_plain_template(self):
        with open(os.path.join(self.root, "output_docs", "templates", "t.hwpx"), "wb") as f:
            f.write(b"PK\x03\x04....")
        res, rn = self.run_req(self.wreq(), FakeWrite(protect=False))
        self.assertEqual(res["status"], "ok", res)
        self.assertIn("--protection=preserve", rn.calls[1][0])
        os.remove(os.path.join(self.root, "output_docs", "W", "W.hwpx"))
        res, rn = self.run_req(req("write", "output_docs/W/W_spec.md", {"protection": "required", "no_pictures": True}, rid=RID2),
                               FakeWrite(protect=False))
        self.assertEqual(res["status"], "error", res)              # 보호 필수인데 평문 → 격리
        self.assertIn("--no-pictures", rn.calls[1][0])
        self.assertTrue(any("plaintext_out" in o["path"] for o in res["outputs"]))

    def test_failed_write_quarantines_and_moves_report(self):
        res, _ = self.run_req(self.wreq(), FakeWrite(rc=1))
        self.assertEqual(res["status"], "error")
        self.assertFalse(os.path.exists(os.path.join(self.root, "output_docs", "W", "W.hwpx")))
        self.assertTrue(any(o["path"] == "bridge/quarantine/%s_write_report.md" % RID for o in res["outputs"]))
        self.assertEqual(res["exit_meaning"], core.HWPX_EXIT[1])

    def test_rejects(self):
        head = '```json\n{"template": "output_docs/templates/t.hwpx", "out": "output_docs/W/W.hwpx"}\n```\n# 개요\n'
        cases = (
            ("output_docs/W/a.txt", None, "확장자"),
            ("output_docs/W/n.md", "# 머리 없음\n", "json 머리"),
            ("output_docs/W/o1.md", head.replace("output_docs/W/W.hwpx", "reference/W.hwpx"), "아래에만"),
            ("output_docs/W/o2.md", head.replace("output_docs/W/W.hwpx", "output_docs/W/ts.json"), "확장자"),
            ("output_docs/W/o3.md", head.replace("output_docs/W/W.hwpx", "../W.hwpx"), "저장소 밖"),
            ("output_docs/W/t1.md", head.replace("output_docs/templates/t.hwpx", "output_docs/templates/none.hwpx"), "파일이 없다"),
            ("output_docs/W/t2.md", head.replace("output_docs/templates/t.hwpx", "../t.hwpx"), "저장소 밖"),
            ("output_docs/W/t3.md", head.replace("output_docs/templates/t.hwpx", "bridge/quarantine/x.hwpx"), "입력으로"),
            ("output_docs/W/s1.md", head.replace('"out"', '"table_style": "output_docs/W/none.json", "out"'), "table_style"),
            ("output_docs/W/p1.md", head.replace('"out"', '"profile": "../x/profile.json", "out"'), "profile"),
            ("output_docs/W/p2.md", head.replace('"out"', '"protection": "off", "out"'), "protection"),
            ("output_docs/W/f1.md", head + '![그림](../x.png "80x40")\n', "저장소 밖"),
            ("output_docs/W/f2.md", head + '![그림](output_docs/W/x.exe)\n', "확장자"),
            ("output_docs/W/f3.md", head + '![그림](bridge/quarantine/x.png)\n', "입력으로"),
            ("output_docs/W/c1.md", head + '| a |\n|---|\n| 가<br>![칸](../x.png "40x20") |\n', "저장소 밖"),   # 칸 그림(P-114)
            ("output_docs/W/c2.md", head + '| a |\n|---|\n| ![칸](output_docs/W/x.exe "40x20") |\n', "확장자"),
        )
        self.spec("output_docs/W/x.exe", "x")
        for path, text, why in cases:
            with self.subTest(path=path):
                if text is not None:
                    self.spec(path, text)
                elif path.endswith(".txt"):
                    self.spec(path, "x")
                self.rejects(self.wreq(path=path), contains=why)
        os.makedirs(os.path.join(self.root, "reference"), exist_ok=True)
        self.spec("reference/x.md", head)
        self.rejects(self.wreq(path="reference/x.md"), contains="아래 .md")
        self.rejects(self.wreq({"force": True}), contains="허용하지")
        with open(os.path.join(self.root, "output_docs", "W", "W.hwpx"), "wb") as f:
            f.write(b"x")
        self.rejects(self.wreq(), contains="이미 있다")

    def test_cover_picture_path(self):
        """머리 cover_picture 경로 — 저장소 안·bridge/·.git 밖의 있는 그림만(본문 그림과 같은 자리 규칙, P-190)."""
        def wspec(cover):
            text = WRITE_SPEC.replace('"keys":', '"cover_picture": %s, "keys":' % json.dumps(cover), 1)
            self.assertNotEqual(text, WRITE_SPEC)
            self.spec("output_docs/W/W_spec.md", text)
            return self.wreq()
        cover_cases(self, wspec)
        self.spec("output_docs/cover.png", "png")
        res, rn = self.run_req(wspec({"file": "output_docs/cover.png", "size": [10, 10]}), FakeWrite())
        self.assertEqual(res["status"], "ok", res)

    def test_cover_picture_protected_requires_protection(self):
        with open(os.path.join(self.root, "output_docs", "templates", "t.hwpx"), "wb") as f:
            f.write(b"PK\x03\x04....")                              # 평문 템플릿 — 보호 표지 그림이면 결과도 보호 필수
        for head, want in ((b"BMS DocuRay....", True), (b"\x89PNG....", False)):
            with open(os.path.join(self.root, "output_docs", "cover.png"), "wb") as f:
                f.write(head)
            self.assertIs(core.check_cover(self.root, {"cover_picture": {"file": "output_docs/cover.png"}}), want)
        self.assertIs(core.check_cover(self.root, {}), False)

    def test_missing_figure_is_left_to_writer(self):
        """없는 그림(크기 따옴표가 둥근 따옴표라 경로에 붙은 꼴 포함)은 작성기가 자리 표시로 둔다 — 브리지는 경로만 본다."""
        self.spec("output_docs/W/W_spec.md", WRITE_SPEC.replace('"80x40"', '\u201c80x40\u201d'))
        res, _ = self.run_req(self.wreq(), FakeWrite())
        self.assertEqual(res["status"], "ok", res)

    def test_pin_and_tools(self):
        with open(os.path.join(self.runtime, "write_doc.py"), "a") as f:
            f.write("# changed\n")
        self.rejects(self.wreq(), contains="배포 때와 다르다")
        os.remove(os.path.join(self.runtime, "fake_write.py"))
        self.write_pin()
        self.rejects(self.wreq(), contains="fake_write.py")

    def test_rejected_never_calls_runner(self):
        rn = FakeWrite()
        res, _ = self.run_req(self.wreq(path="output_docs/W/none.md"), rn)
        self.assertEqual(res["status"], "rejected")
        self.assertEqual(rn.calls, [])


class TestRealWriteCli(TestHwpxWrite):
    """브리지 write 명령줄을 스킬 작성기(write_doc·fake_write)의 실제 인자 꼴로 확인한다."""
    def test_parses(self):
        real = os.path.join(os.path.dirname(REAL_INSERT), "write_doc.py")
        if not os.path.isfile(real):
            self.skipTest("doc-writer/runtime/write_doc.py 가 없다")
        res, rn = self.run_req(self.wreq({"no_pictures": True}), FakeWrite())
        src = open(real, encoding="utf-8").read()
        for flag in ("--timeout", "--protection", "--no-pictures"):
            self.assertIn('ap.add_argument("%s"' % flag, src)
        fake = open(os.path.join(os.path.dirname(real), "fake_write.py"), encoding="utf-8").read()
        self.assertIn('"--dummy"', fake)
        self.assertEqual(rn.calls[0][0][4:], ["--dummy", "--project-root=" + os.path.realpath(self.root)])


class TestShippedPin(unittest.TestCase):
    """스킬과 함께 싣는 insert_pin.json 이 같은 skills 폴더의 doc-writer 작성 도구 지문과 같다 — 설치 직후 write·insert·figpack 이
    돈다. 작성 도구를 고치면 이 시험이 실패한다: 검토 뒤 bridge_core.write_pin() 으로 다시 적는다."""
    def test_pin_matches_installed_tools(self):
        if not os.path.isdir(os.path.join(core.SKILLS_DIR, "doc-writer", "runtime")):
            self.skipTest("같은 skills 폴더에 doc-writer/runtime 이 없다")
        with open(core.INSERT_PIN, encoding="utf-8") as f:
            pin = json.load(f)["dirs"]
        cur = core.insert_fingerprint()        # 이 skills 폴더에 설치된 도구 폴더만 — 설치하지 않은 sdd-uml·icd-writer 는 빠진다(P-101)
        self.assertEqual({k: pin.get(k) for k in cur}, cur)
        self.assertTrue(set(cur) <= set(pin))  # 라이브러리 지문에는 다른 파이프라인의 도구 폴더가 더 있을 수 있다(그 연산은 도구가 없어 거절)

    def test_tree_sha_ignores_line_endings(self):
        """git autocrlf 로 받은 CRLF 사본과 LF 사본은 같은 지문 — 내용이 바뀌면 다른 지문(P-208)."""
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            for d, body in ((a, b"x = 1\r\ny = 2\r\n"), (b, b"x = 1\ny = 2\n")):
                with open(os.path.join(d, "t.py"), "wb") as f:
                    f.write(body)
            self.assertEqual(core.tree_sha(a), core.tree_sha(b))
            with open(os.path.join(b, "t.py"), "wb") as f:
                f.write(b"x = 1\ny = 3\n")
            self.assertNotEqual(core.tree_sha(a), core.tree_sha(b))


# ---------------------------------------------------------------------------- sdd: SDD 4·5장 그림·검사·명세(sdd-uml 스킬)
SDD_MODEL = {"schema": "sdd-uml/1", "profile": "sdd-v1-common", "csci": {"name": "가", "abbr": "ABC"}, "cscs": []}


class FakeSdd:
    """sdd_uml.py 흉내: all 이면 --out 명세·보고·img/ 그림을 만들고 요약 줄을 낸다."""
    def __init__(self, rc=0):
        self.calls, self.timeouts, self.rc = [], [], rc

    def __call__(self, cmd, timeout):
        self.calls.append(cmd)
        self.timeouts.append(timeout)
        if cmd[2] == "merge":                                       # 전체 실행 개념도(P-084): --out 폴더에 보고·원본·그림
            out = [c.split("=", 1)[1] for c in cmd if c.startswith("--out=")][0]
            os.makedirs(os.path.join(out, "img"), exist_ok=True)
            os.makedirs(os.path.join(out, "uml"), exist_ok=True)
            for n, b in (("sdd_uml_merge_report.json", b"{}"), (os.path.join("uml", "EXEC_ALL.puml"), b"@startuml"),
                         (os.path.join("img", "EXEC_ALL.png"), b"\x89PNG")):
                with open(os.path.join(out, n), "wb") as f:
                    f.write(b)
        if cmd[2] == "all":
            opts = {c.split("=", 1)[0]: c.split("=", 1)[1] for c in cmd if c.startswith("--") and "=" in c}
            md = os.path.dirname(cmd[3])
            with open(opts["--out"], "w", encoding="utf-8") as f:
                f.write("# 가 SDD 명세 — sdd_uml.py build 가 만든다(손으로 고치지 않는다)\n")
            with open(os.path.join(md, "sdd_uml_report.json"), "w", encoding="utf-8") as f:
                f.write("{}")
            os.makedirs(os.path.join(md, "img"), exist_ok=True)
            with open(os.path.join(md, "img", "D-ABC-X-SFR-001_ACT.png"), "wb") as f:
                f.write(b"\x89PNG")
        return self.rc, "sdd-uml %s — %s\n  작성 필요 3건\n" % (cmd[2], "OK" if self.rc == 0 else "FAIL(%d)" % self.rc)


class SddBase(InsertBase):
    def setUp(self):
        InsertBase.setUp(self)
        rt = os.path.join(core.SKILLS_DIR, "sdd-uml", "runtime")
        be = os.path.join(core.SKILLS_DIR, "sdd-uml", "backends", "plantuml", "scripts")
        os.makedirs(rt)
        os.makedirs(be)
        for p in (os.path.join(rt, "sdd_uml.py"), os.path.join(be, "plantuml_backend.py")):
            with open(p, "w") as f:
                f.write("# fake\n")
        self.write_pin()
        self.model("output_docs/SDD/ABC/model.json", SDD_MODEL)
        for k in core.SDD_ENV_BLOCK:
            old = os.environ.pop(k, None)
            if old is not None:
                self.addCleanup(os.environ.__setitem__, k, old)

    def model(self, rel, d):
        p = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
        return rel

    def sreq(self, args=None, path="output_docs/SDD/ABC/model.json"):
        return req("sdd", path, args or {})


class TestSdd(SddBase):
    def test_all_command_outputs_and_tail(self):
        res, rn = self.run_req(self.sreq(), FakeSdd())
        self.assertEqual(res["status"], "ok", res)
        cmd = rn.calls[0]
        self.assertEqual(cmd[1], os.path.realpath(os.path.join(core.SKILLS_DIR, "sdd-uml", "runtime", "sdd_uml.py")))
        self.assertEqual(cmd[2:4], ["all", os.path.realpath(os.path.join(self.root, "output_docs/SDD/ABC/model.json"))])
        self.assertIn("--strict-text", cmd)
        self.assertIn("--profile=sdd-v1-common", cmd)                     # 모델의 profile
        self.assertTrue(any(c.endswith(os.path.join("ABC", "ABC_SDD45_spec.md")) for c in cmd if c.startswith("--out=")))
        self.assertEqual(rn.timeouts, [core.SDD_TIMEOUT_SEC])
        paths = {o["path"] for o in res["outputs"]}
        self.assertIn("output_docs/SDD/ABC/ABC_SDD45_spec.md", paths)
        self.assertIn("output_docs/SDD/ABC/sdd_uml_report.json", paths)
        self.assertIn("output_docs/SDD/ABC/img/D-ABC-X-SFR-001_ACT.png", paths)
        self.assertIn("작성 필요 3건", res["stdout_tail"])
        self.assertEqual(res["exit_meaning"], core.SDD_EXIT[0])
        self.assertFalse(res["protection_required"])

    def test_rerun_overwrites_own_spec_only(self):
        self.run_req(self.sreq(), FakeSdd())
        res, _ = self.run_req(self.sreq(), FakeSdd())                       # sdd 가 만든 명세는 다시 쓴다
        self.assertEqual(res["status"], "ok", res)
        with open(os.path.join(self.root, "output_docs/SDD/ABC/ABC_SDD45_spec.md"), "w", encoding="utf-8") as f:
            f.write("# 손으로 쓴 명세\n")
        self.rejects(self.sreq(), contains="sdd 가 만든 명세가 아니다")

    def test_doctor_and_args(self):
        res, rn = self.run_req(self.sreq({"step": "doctor", "profile": "sdd-v1"}), FakeSdd())
        self.assertEqual(res["status"], "ok", res)
        self.assertEqual(rn.calls[0][2:], ["doctor", os.path.realpath(os.path.join(self.root, "output_docs/SDD/ABC/model.json")),
                                           "--profile=sdd-v1", "--project-root=" + os.path.realpath(self.root)])
        res, rn = self.run_req(self.sreq({"relayout": True, "out": "output_docs/SDD/ABC/ABC_r2_spec.md"}), FakeSdd())
        self.assertIn("--relayout", rn.calls[0])
        self.assertTrue(any(c.endswith("ABC_r2_spec.md") for c in rn.calls[0]))

    def test_merge(self):                                           # P-084 — 팀원 모델을 모아 전체 실행 개념도
        self.model("output_docs/SDD/OIG/model.json", dict(SDD_MODEL, csci={"name": "영상", "abbr": "OIG"}))
        args = {"step": "merge", "models": ["output_docs/SDD/OIG/model.json"], "merge_out": "output_docs/SDD/ALL"}
        res, rn = self.run_req(self.sreq(args), FakeSdd())
        self.assertEqual(res["status"], "ok", res)
        r = os.path.realpath
        self.assertEqual(rn.calls[0][2:6], ["merge", r(os.path.join(self.root, "output_docs/SDD/ABC/model.json")),
                                            r(os.path.join(self.root, "output_docs/SDD/OIG/model.json")),
                                            "--out=" + r(os.path.join(self.root, "output_docs/SDD/ALL"))])
        paths = {o["path"] for o in res["outputs"]}
        self.assertTrue({"output_docs/SDD/ALL/sdd_uml_merge_report.json", "output_docs/SDD/ALL/uml/EXEC_ALL.puml",
                         "output_docs/SDD/ALL/img/EXEC_ALL.png"} <= paths, paths)
        res, _ = self.run_req(self.sreq(args), FakeSdd())               # 다시 취합 — 자기 결과 폴더는 덮는다
        self.assertEqual(res["status"], "ok", res)
        os.makedirs(os.path.join(self.root, "output_docs/SDD/OTHER"))
        with open(os.path.join(self.root, "output_docs/SDD/OTHER/a.txt"), "w") as f:
            f.write("x")
        for bad, why in ((dict(args, merge_out="output_docs/SDD/OTHER"), "merge 결과도 아니다"),
                         (dict(args, merge_out="reference/ALL"), "merge_out"),
                         (dict(args, models=["output_docs/SDD/ABC/model.json"]), "두 번"),
                         (dict(args, models=["output_docs/SDD/none/model.json"]), "파일이 없다"),
                         (dict(args, models=[]), "models"),
                         (dict(args, models="output_docs/SDD/OIG/model.json"), "models"),
                         ({"step": "merge", "merge_out": "output_docs/SDD/ALL"}, "models"),
                         (dict(args, out="output_docs/SDD/ALL/x_spec.md"), "out")):
            with self.subTest(bad=bad):
                self.rejects(self.sreq(bad), contains=why)
        self.model("reference/m.json", SDD_MODEL)
        self.rejects(self.sreq(dict(args, models=["reference/m.json"])), contains="설계 모델은")

    def test_failure_meaning(self):
        res, _ = self.run_req(self.sreq(), FakeSdd(rc=1))
        self.assertEqual(res["status"], "error")
        self.assertEqual(res["exit_meaning"], core.SDD_EXIT[1])

    def test_rejects(self):
        self.model("reference/model.json", SDD_MODEL)
        self.rejects(self.sreq(path="reference/model.json"), contains="설계 모델은")
        self.model("output_docs/SDD/X/model.json", {"schema": "other"})
        self.rejects(self.sreq(path="output_docs/SDD/X/model.json"), contains="sdd-uml 모델이 아니다")
        self.rejects(self.sreq({"profile": "../x"}), contains="profile")
        self.rejects(self.sreq({"step": "render"}), contains="step")
        self.rejects(self.sreq({"out": "reference/a_spec.md"}), contains="out")
        self.rejects(self.sreq({"out": "output_docs/SDD/ABC/a.md"}), contains="_spec.md")
        self.rejects(self.sreq({"cmd": "x"}), contains="허용하지 않는 인자")
        self.rejects(req("sdd", "output_docs/SDD/ABC/model.md", {}), contains="model.json")

    def test_env_block(self):
        for k in core.SDD_ENV_BLOCK:
            with self.subTest(k=k):
                os.environ[k] = "x"
                try:
                    self.rejects(self.sreq(), contains=k)
                finally:
                    del os.environ[k]

    def test_pin_per_skill(self):
        with open(os.path.join(core.SKILLS_DIR, "sdd-uml", "runtime", "sdd_uml.py"), "a") as f:
            f.write("# changed\n")
        self.rejects(self.sreq(), contains="배포 때와 다르다")                 # sdd-uml 이 바뀌면 sdd 만 거절
        core.validate_request(raw(req("insert", "reference/form.hwpx", self.args())), RID, self.root)
        self.write_pin()
        with open(core.INSERT_PIN, encoding="utf-8") as f:
            pin = json.load(f)
        del pin["dirs"]["sdd-uml/runtime"]
        with open(core.INSERT_PIN, "w", encoding="utf-8") as f:
            json.dump(pin, f)
        self.rejects(self.sreq(), contains="배포 때와 다르다")                 # 지문에 없으면 거절

    def test_tool_missing(self):
        os.remove(os.path.join(core.SKILLS_DIR, "sdd-uml", "runtime", "sdd_uml.py"))
        self.rejects(self.sreq(), contains="sdd-uml 스킬")

    def test_rejected_never_calls_runner(self):
        rn = FakeSdd()
        res, _ = self.run_req(self.sreq(path="output_docs/SDD/none/model.json"), rn)
        self.assertEqual(res["status"], "rejected")
        self.assertEqual(rn.calls, [])


class TestRealSddCli(unittest.TestCase):
    """브리지 sdd 명령줄이 스킬 sdd_uml.py 의 실제 인자 꼴과 맞는다(같은 skills 폴더에 sdd-uml 이 있을 때)."""
    def test_flags(self):
        real = os.path.join(os.path.dirname(os.path.abspath(core.__file__)), "..", "..", "sdd-uml", "runtime", "sdd_uml.py")
        if not os.path.isfile(real):
            self.skipTest("sdd-uml/runtime/sdd_uml.py 가 없다")
        src = open(real, encoding="utf-8").read()
        for flag in ("--out", "--profile", "--relayout", "--strict-text"):
            self.assertIn('ap.add_argument("%s"' % flag, src)
        self.assertIn('choices=["doctor", "gen", "lint", "render", "check", "build", "all", "merge"]', src)
        self.assertIn('ap.add_argument("more", nargs="*"', src)                  # merge: 나머지 model.json(P-084)


# ---------------------------------------------------------------------------- icd: ICD 그림·검사(icd-writer 스킬 — sdd-uml 엔진)
class FakeIcd:
    """icd_render_check.py 흉내: --out 그림·--report 보고·uml/icd_style.puml 을 만들고 요약 줄(70 + 끝 1)을 낸다."""
    def __init__(self, rc=0):
        self.calls, self.timeouts, self.rc = [], [], rc

    def __call__(self, cmd, timeout):
        self.calls.append(cmd)
        self.timeouts.append(timeout)
        opts = {c.split("=", 1)[0]: c.split("=", 1)[1] for c in cmd if c.startswith("--") and "=" in c}
        os.makedirs(opts["--out"], exist_ok=True)
        with open(os.path.join(opts["--out"], "IE-0270_SEQ.png"), "wb") as f:
            f.write(b"\x89PNG")
        with open(opts["--report"], "w", encoding="utf-8") as f:
            json.dump({"tool": "icd_render_check", "ok": self.rc == 0}, f, indent=1)
        with open(os.path.join(cmd[2], "icd_style.puml"), "w", encoding="utf-8") as f:
            f.write("skinparam dpi 200\n")
        lines = ['  IE-0270_SEQ.puml  SEQ  150×80 mm (명세 "150x80")  글자 9.7pt  통과'] * 70
        return self.rc, "\n".join(lines + ["icd_render_check — %s · 그림 1 · 위반 그림 0" % ("OK" if self.rc == 0 else "FAIL")]) + "\n"


class IcdBase(SddBase):
    def setUp(self):
        SddBase.setUp(self)
        rt = os.path.join(core.SKILLS_DIR, "icd-writer", "runtime")
        os.makedirs(rt)
        with open(os.path.join(rt, "icd_render_check.py"), "w") as f:
            f.write("# fake\n")
        self.write_pin()
        self.uml = os.path.join(self.root, "output_docs", "ICD", "MHS", "uml")
        os.makedirs(self.uml)
        with open(os.path.join(self.uml, "IE-0270_SEQ.puml"), "w", encoding="utf-8") as f:
            f.write("@startuml IE-0270_SEQ\n!include icd_style.puml\n@enduml\n")

    def ireq(self, args=None, path="output_docs/ICD/MHS/uml"):
        return req("icd", path, args or {})


class TestIcd(IcdBase):
    def test_command_outputs_and_tail(self):
        res, rn = self.run_req(self.ireq(), FakeIcd())
        self.assertEqual(res["status"], "ok", res)
        cmd, r = rn.calls[0], os.path.realpath
        mhs = os.path.join(self.root, "output_docs", "ICD", "MHS")
        self.assertEqual(cmd[1], r(os.path.join(core.SKILLS_DIR, "icd-writer", "runtime", "icd_render_check.py")))
        self.assertEqual(cmd[2], r(self.uml))
        self.assertIn("--out=" + r(os.path.join(mhs, "img")), cmd)
        self.assertIn("--report=" + r(os.path.join(mhs, "icd_render_report.json")), cmd)
        self.assertIn("--summary", cmd)
        self.assertIn("--project-root=" + r(self.root), cmd)
        self.assertNotIn("--templates", cmd)
        self.assertNotIn("--draft", cmd)                                     # 워커는 제출용 그림만
        self.assertFalse([c for c in cmd if c.startswith("--profile")])
        self.assertEqual(rn.timeouts, [core.ICD_TIMEOUT_SEC])
        paths = {o["path"] for o in res["outputs"]}
        self.assertTrue({"output_docs/ICD/MHS/icd_render_report.json", "output_docs/ICD/MHS/img/IE-0270_SEQ.png",
                         "output_docs/ICD/MHS/uml/icd_style.puml"} <= paths, paths)
        self.assertEqual(res["exit_meaning"], core.ICD_EXIT[0])
        self.assertFalse(res["protection_required"])
        self.assertTrue(res["uml_sha"])
        self.assertNotIn("src_sha256", res)
        tail = res["stdout_tail"].splitlines()
        self.assertEqual(len(tail), 60)                                     # 마지막 60줄 — 끝 요약이 남는다
        self.assertTrue(tail[-1].startswith("icd_render_check — OK"))

    def test_args_and_rerun(self):
        res, rn = self.run_req(self.ireq({"templates": True, "profile": "sdd-v1-common"}), FakeIcd())
        self.assertEqual(res["status"], "ok", res)
        self.assertIn("--templates", rn.calls[0])
        self.assertIn("--profile=sdd-v1-common", rn.calls[0])
        res, _ = self.run_req(self.ireq(), FakeIcd())                       # 그 도구가 만든 보고는 다시 쓴다
        self.assertEqual(res["status"], "ok", res)
        with open(os.path.join(self.root, "output_docs/ICD/MHS/icd_render_report.json"), "w", encoding="utf-8") as f:
            f.write('{"tool": "other"}')
        self.rejects(self.ireq(), contains="icd 도구 보고가 아니다")

    def test_via_worker(self):
        res, _ = self.via_worker(self.ireq(), FakeIcd())
        self.assertEqual(res["status"], "ok", res)

    def test_failure_meaning(self):
        res, _ = self.run_req(self.ireq(), FakeIcd(rc=1))
        self.assertEqual(res["status"], "error")
        self.assertEqual(res["exit_meaning"], core.ICD_EXIT[1])
        res, _ = self.run_req(self.ireq(), FakeIcd(rc=3))
        self.assertEqual(res["exit_meaning"], core.ICD_EXIT[3])

    def test_rejects(self):
        for d in ("reference/uml", "output_docs/ICD/Y/figs"):
            os.makedirs(os.path.join(self.root, d))
            with open(os.path.join(self.root, d, "a_SEQ.puml"), "w") as f:
                f.write("x")
        os.makedirs(os.path.join(self.root, "output_docs", "ICD", "EMPTY", "uml"))
        with open(os.path.join(self.root, "output_docs", "ICD", "EMPTY", "uml", "icd_style.puml"), "w") as f:
            f.write("x")
        for path, why in (("reference/uml", "uml 폴더만"),
                          ("output_docs/ICD/EMPTY/uml", "그림 원본(.puml)이 없다"),
                          ("output_docs/ICD/Y/figs", "그림 원본 폴더(이름 uml"),
                          ("output_docs/ICD/MHS/uml/IE-0270_SEQ.puml", "그림 원본 폴더(이름 uml"),
                          ("output_docs/ICD/NONE/uml", "그림 원본 폴더(이름 uml"),
                          ("output_docs", "그림 원본 폴더(이름 uml"),
                          ("../outside/uml", "저장소 밖")):
            with self.subTest(path=path):
                self.rejects(self.ireq(path=path), contains=why)
        self.rejects(self.ireq({"profile": "../x"}), contains="profile")
        self.rejects(self.ireq({"draft": True}), contains="허용하지 않는 인자")
        self.rejects(self.ireq({"templates": "yes"}), contains="true/false")
        self.rejects(req("icd", "reference/form.hwpx", {}), contains="그림 원본")
        with open(os.path.join(self.root, "output_docs/ICD/MHS/img"), "w") as f:     # img 자리에 파일
            f.write("x")
        self.rejects(self.ireq(), contains="img")

    def test_too_many_figures(self):
        old = core.ICD_MAX_FIGS
        self.addCleanup(setattr, core, "ICD_MAX_FIGS", old)
        core.ICD_MAX_FIGS = 1
        with open(os.path.join(self.uml, "IE-0280_SEQ.puml"), "w", encoding="utf-8") as f:
            f.write("x")
        self.rejects(self.ireq(), contains="너무 많다")

    def test_env_block(self):
        for k in core.SDD_ENV_BLOCK:
            with self.subTest(k=k):
                os.environ[k] = "x"
                try:
                    self.rejects(self.ireq(), contains=k)
                finally:
                    del os.environ[k]

    def test_pin_covers_icd_and_engine(self):
        for rel in (("icd-writer", "runtime", "icd_render_check.py"), ("sdd-uml", "runtime", "sdd_uml.py"),
                    ("sdd-uml", "backends", "plantuml", "scripts", "plantuml_backend.py")):
            with self.subTest(rel=rel):
                with open(os.path.join(core.SKILLS_DIR, *rel), "a") as f:
                    f.write("# changed\n")
                self.rejects(self.ireq(), contains="배포 때와 다르다")         # icd 도구나 그 엔진(sdd-uml)이 바뀌면 거절
                self.write_pin()
        with open(os.path.join(core.SKILLS_DIR, "icd-writer", "runtime", "icd_render_check.py"), "a") as f:
            f.write("# changed again\n")
        core.validate_request(raw(req("sdd", "output_docs/SDD/ABC/model.json", {})), RID, self.root)   # icd-writer 만 바뀌면 sdd 는 돈다
        self.rejects(self.ireq(), contains="배포 때와 다르다")
        self.write_pin()
        with open(core.INSERT_PIN, encoding="utf-8") as f:
            pin = json.load(f)
        self.assertIn("icd-writer/runtime", pin["dirs"])
        del pin["dirs"]["icd-writer/runtime"]
        with open(core.INSERT_PIN, "w", encoding="utf-8") as f:
            json.dump(pin, f)
        self.rejects(self.ireq(), contains="배포 때와 다르다")                 # 지문에 없으면 거절

    def test_tool_or_engine_missing(self):
        shutil.rmtree(os.path.join(core.SKILLS_DIR, "sdd-uml"))
        self.rejects(self.ireq(), contains="sdd-uml 스킬")
        shutil.rmtree(os.path.join(core.SKILLS_DIR, "icd-writer"))
        self.rejects(self.ireq(), contains="icd-writer 스킬")

    def test_link_in_uml_rejected(self):
        target = os.path.join(self.root, "reference", "secret_SEQ.puml")
        with open(target, "w") as f:
            f.write("x")
        try:
            os.symlink(target, os.path.join(self.uml, "X_SEQ.puml"))
        except (OSError, NotImplementedError, AttributeError):
            self.skipTest("링크를 만들 수 없다")
        self.rejects(self.ireq(), contains="링크")

    def test_rejected_never_calls_runner(self):
        rn = FakeIcd()
        res, _ = self.run_req(self.ireq(path="output_docs/ICD/NONE/uml"), rn)
        self.assertEqual(res["status"], "rejected")
        self.assertEqual(rn.calls, [])


class TestRealIcdCli(unittest.TestCase):
    """브리지 icd 명령줄이 스킬 icd_render_check.py 의 실제 인자 꼴과 맞는다(같은 skills 폴더에 icd-writer 가 있을 때)."""
    def test_flags(self):
        real = os.path.join(os.path.dirname(os.path.abspath(core.__file__)), "..", "..", "icd-writer", "runtime", "icd_render_check.py")
        if not os.path.isfile(real):
            self.skipTest("icd-writer/runtime/icd_render_check.py 가 없다")
        src = open(real, encoding="utf-8").read()
        for flag in ("--out", "--report", "--summary", "--templates", "--profile", "--project-root"):
            self.assertIn('ap.add_argument("%s"' % flag, src)
        self.assertIn('{"tool": "icd_render_check"', src)                   # 브리지가 다시 써도 되는 보고의 표지(ICD_REPORT_MARK)
        self.assertIn(core.ICD_REPORT_MARK, json.dumps({"tool": "icd_render_check"}, indent=1))


class TestIcdMutations(unittest.TestCase):
    """icd 통제를 일부러 끄면 대응 시험이 실패해야 한다(TestHwpxMutations 와 같은 방법 — 그 시험들은 다시 돌리지 않는다)."""
    run_case = TestHwpxMutations.run_case
    mutate = TestHwpxMutations.mutate

    def test_M30_icd_folder_checks(self):
        def loose(root, real, args):
            p = os.path.dirname(real)
            return {"img_dir": os.path.join(p, "img"), "report": os.path.join(p, core.ICD_REPORT), "profile": args.get("profile")}
        self.mutate("check_icd", loose, TestIcd, "test_rejects")
        self.mutate("check_icd", loose, TestIcd, "test_too_many_figures")

    def test_M31_icd_pin_covers_engine(self):
        self.mutate("PIN_DIRS_BY_SKILL", dict(core.PIN_DIRS_BY_SKILL, **{"icd-writer": core.ICD_PIN_DIRS}), TestIcd,
                    "test_pin_covers_icd_and_engine")

    def test_M32_icd_tail(self):
        self.mutate("safe_tail_hwpx", lambda t, op=None: t, TestIcd, "test_command_outputs_and_tail")


class TestIcdHardLinks(IcdBase):
    """검토 반영: 하드 링크(관리자 권한 없이 만들 수 있다)도 링크로 거절한다 — uml 파일·보고 자리."""
    def test_hardlink_in_uml_rejected(self):
        target = os.path.join(self.root, "reference", "secret_SEQ.puml")
        with open(target, "w") as f:
            f.write("x")
        try:
            os.link(target, os.path.join(self.uml, "X_SEQ.puml"))
        except (OSError, NotImplementedError, AttributeError):
            self.skipTest("하드 링크를 만들 수 없다")
        self.rejects(self.ireq(), contains="링크")

    def test_report_hardlink_rejected(self):
        self.run_req(self.ireq(), FakeIcd())                            # 그 도구가 만든 보고가 생긴다
        rep = os.path.join(self.root, "output_docs/ICD/MHS/icd_render_report.json")
        other = os.path.join(self.root, "output_docs", "other.json")
        os.replace(rep, other)
        try:
            os.link(other, rep)                                         # 표지는 있지만 다른 파일과 이름을 나눈다
        except (OSError, NotImplementedError, AttributeError):
            self.skipTest("하드 링크를 만들 수 없다")
        self.rejects(self.ireq(), contains="icd 도구 보고가 아니다")


class TestIcdLinkMutation(unittest.TestCase):
    """하드 링크 검사를 심볼릭 링크 검사로 되돌리면(검토 전) 대응 시험이 실패해야 한다."""
    run_case = TestHwpxMutations.run_case
    mutate = TestHwpxMutations.mutate

    def test_M33_hardlink_check(self):
        d = tempfile.mkdtemp(prefix="hl_")
        self.addCleanup(shutil.rmtree, d, True)
        try:
            open(os.path.join(d, "a"), "w").close()
            os.link(os.path.join(d, "a"), os.path.join(d, "b"))
        except (OSError, NotImplementedError, AttributeError):
            self.skipTest("하드 링크를 만들 수 없다")
        self.mutate("_linked", os.path.islink, TestIcdHardLinks, "test_hardlink_in_uml_rejected")
