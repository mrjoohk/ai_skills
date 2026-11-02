#!/usr/bin/env python3
"""hwpx-drm 실측 E1~E6 (설계 §7) — 사용자 PC에서 실행. 판정까지 자동으로 하고 요약 .md 를 남긴다.

    python <hwp-backend>/e2e/hwpx_drm_e2e.py --project-root <프로젝트>
    (실측은 명시적으로 실행하며 한/글 창을 모두 닫는다. --help는 앱을 실행하지 않는다.)

- 실문서(reference/template_backup)는 읽기만 한다. 실행 전후 해시로 바뀌지 않았는지 확인한다.
- 쓰기 시험(E3~E5)은 합성 DRM 문서 _drmtest/syn_fixture.hwpx 로만 한다. 준비 도구는 같은 backend의
  dev/capture_hwpml.py 이며, 실제 실행 전에 --help로 --work·--skip-vocab 옵션과 출력 위치를 확인한다.
- 읽기 결과 .md(DRM 미보호 평문)는 _drmtest/e2e/hwpx_md 에 생긴다. 요약 _drmtest/e2e/E_summary.md 에는
  숫자·위치 ID·합성 표지만 적는다(본문 없음).
종료코드 = FAIL 개수 (0 이면 전부 통과) · 98 = 전부 건너뜀 · 99 = 한/글 실행 중
"""
import argparse
import datetime
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
# The backend travels with this driver, both inside a shared skill and tools/hwpx-drm.
SKILL = HERE.parent
CLI = SKILL / "scripts" / "hwpx_drm.py"
sys.path.insert(0, str(SKILL / "scripts"))
import hwp_session as hs        # noqa: E402


def project_root(explicit=None, start=None):
    """CLI/env override, then Git root; workspace-wide rules are not a project."""
    selected = explicit if explicit is not None else os.environ.get("AI_PROJECT_ROOT")
    if selected:
        root = Path(selected).expanduser().resolve()
        if not root.is_dir():
            raise ValueError("작업 프로젝트 폴더가 없다: %s" % root)
        return root
    start = Path(start or Path.cwd()).resolve()
    folders = []
    for folder in (start, *start.parents):
        if folder != start and (folder / "ai_skills/skills/pipelines.json").is_file():
            break
        folders.append(folder)
    for folder in folders:
        if (folder / ".git").exists():
            return folder
    for folder in folders:
        if any((folder / mark).is_file() for mark in ("PROJECT_RULES.md", "AGENTS.md", "CLAUDE.md")):
            return folder
    return start


def hwp_executable(explicit=None):
    """Find the executable for the optional running-app refusal check, without launching it."""
    selected = explicit if explicit is not None else os.environ.get("HWP_EXE")
    if selected:
        path = Path(selected).expanduser().resolve()
        if not path.is_file():
            raise ValueError("한/글 실행파일이 없다: %s" % path)
        return str(path)
    executable = shutil.which("Hwp.exe")
    if executable:
        return executable
    for key in ("ProgramFiles(x86)", "ProgramFiles"):
        base = os.environ.get(key)
        if base:
            found = sorted(Path(base).glob("Hnc/Office */HOffice*/Bin/Hwp.exe"), reverse=True)
            if found:
                return str(found[0])
    return None


# Import/help must not validate a stale environment before explicit CLI overrides exist.
ROOT = Path.cwd().resolve()
TPL = ROOT / "reference" / "template_backup"
SYN = ROOT / "_drmtest" / "syn_fixture.hwpx"
WORK = ROOT / "_drmtest" / "e2e"
MD = WORK / "hwpx_md"
HWP_EXE = None  # Resolved only for an explicit main() invocation.


def configure_project(root=None, hwp_exe=None):
    global ROOT, TPL, SYN, WORK, MD, HWP_EXE
    ROOT = project_root(root)
    TPL = ROOT / "reference" / "template_backup"
    SYN = ROOT / "_drmtest" / "syn_fixture.hwpx"
    WORK = ROOT / "_drmtest" / "e2e"
    MD = WORK / "hwpx_md"
    HWP_EXE = hwp_executable(hwp_exe)


def display_path(path):
    """Shared code may be outside the project; reporting must not fail on that path."""
    try:
        return str(Path(path).relative_to(ROOT))
    except ValueError:
        return str(path)

ROWS = []


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def cli(name, *args):
    """CLI 를 자식 프로세스로. (종료코드, 표준출력, 초, JSON 결과 또는 None)"""
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1", AI_PROJECT_ROOT=str(ROOT))
    cmd = [sys.executable, str(CLI)] + [str(a) for a in args] + ["--log", str(WORK / ("%s.log.md" % name))]
    t = time.time()
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, cwd=str(ROOT))
    secs = round(time.time() - t, 1)
    out = p.stdout + p.stderr
    js = None
    lines = p.stdout.splitlines()
    try:
        a = next(i for i, l in enumerate(lines) if l.startswith("{"))
        b = max(i for i, l in enumerate(lines) if l.startswith("}"))
        js = json.loads("\n".join(lines[a:b + 1]))
    except (StopIteration, ValueError):
        pass
    return p.returncode, out, secs, js


def check(step, what, ok, actual, secs=None, note=""):
    ROWS.append((step, what, "PASS" if ok else "FAIL", str(actual), "" if secs is None else secs, note))
    print("[%s] %s %s - %s %s" % (step, "PASS" if ok else "FAIL", what, actual, note), flush=True)
    return ok


def skip(step, what, why):
    ROWS.append((step, what, "SKIP", "", "", why))
    print("[%s] SKIP %s - %s" % (step, what, why), flush=True)


def temp_residue():
    return sorted(p.name for p in Path(tempfile.gettempdir()).glob("Hwp*.tmp"))


def snapshot():
    """스킬이 파일을 만들 수 있는 곳만 본다: 원본 폴더, 스킬 폴더, 프로젝트 최상위, 시험 폴더.
    프로젝트 전체를 보면 같은 시각 다른 작업(예: MS Office 세션의 logs/ 기록)이 거짓 FAIL 을 낸다 (F-082)."""
    out = set()
    for d in (TPL, SKILL, HERE):
        if d.exists():
            out |= {p for p in d.rglob("*") if p.is_file() and "__pycache__" not in p.parts}
    out |= {p for p in ROOT.iterdir() if p.is_file()}
    return out


def wait_no_hwp(sec=15):
    for _ in range(sec * 4):
        if not hs.hwp_pids():
            return True
        time.sleep(0.25)
    return False


# ------------------------------------------------------------------ E1·E2 읽기 (실문서)

def e1_e2():
    docs = sorted(TPL.glob("*.hwpx"), key=lambda p: p.stat().st_size)
    if not docs:
        skip("E1", "실문서", "reference/template_backup/*.hwpx 없음")
        return
    hashes = {p.name: sha(p) for p in docs}
    tmp0 = temp_residue()
    before = snapshot()
    sdp = TPL / "SDP.hwpx"
    if sdp.exists():
        code, out, secs, js = cli("E1_inspect_SDP", "inspect", sdp, "--md-dir", MD, "--json")
        st = (js or {}).get("stats", {})
        check("E1", "SDP inspect 종료코드 0", code == 0, code, secs)
        check("E1", "SDP 표 87 · 셀 1,753", (st.get("tables"), st.get("cells")) == (87, 1753),
              (st.get("tables"), st.get("cells")))
        check("E1", "SDP 파싱 누락 없음(coverage)", js is not None and js.get("coverage_mismatch") == {},
              (js or {}).get("coverage_mismatch"))
        check("E1", "SDP 10초 이내 (한/글 기동 포함)", secs <= 10, secs, note="내부 %s" % (js or {}).get("timing"))
        check("E6", "보안모듈 등록 - 경고 없음", "보안승인 모듈 미등록" not in out, "경고 있음" if "미등록" in out else "없음")
        open_t = ((js or {}).get("timing") or {}).get("open")
        check("E6", "열기 5초 미만 (접근 허용 팝업 대기 없음)", open_t is not None and open_t < 5, open_t)
        check("E2", "SDP 격자 덮기 - 불일치 표 0", st.get("grid_bad_tables") == 0, st.get("grid_bad_tables"))
        code, out, secs, _ = cli("E1_outline_SDP", "outline", sdp, "--md-dir", MD)
        check("E1", "SDP outline 종료코드 0", code == 0, code, secs, out.strip().splitlines()[-2] if out.strip() else "")
        code, out, secs, js = cli("E1_search_SDP", "search", sdp, "--md-dir", MD, "--pattern", "ZZZ_없는말", "--json")
        check("E1", "SDP search 0건도 정상(종료코드 0)", code == 0 and js == {"hits": []}, code, secs)
        code, out, secs, js = cli("E2_tables_SDP", "tables", sdp, "--md-dir", MD, "--json")
        bad = [t["id"] for t in (js or {}).get("tables", []) if not t["grid_ok"]]
        check("E2", "SDP tables 종료코드 0 · 격자 불일치 0", code == 0 and not bad, (code, len(bad)), secs, ",".join(bad[:5]))
    else:
        skip("E1", "SDP", "SDP.hwpx 없음")
    # 모든 템플릿: 파서가 실제 구조를 다 덮는지 (표·셀 수 = 원문 태그 수, 모르는 개체, 격자)
    for p in docs:
        code, out, secs, js = cli("E1_inspect_%s" % p.stem, "inspect", p, "--md-dir", MD, "--json")
        st = (js or {}).get("stats", {})
        note = "표 %s 셀 %s 메모 %s 머리말 %s 각주 %s 글상자 %s 제목 %s(%s) 모르는개체 %s 정리 %s" % (
            st.get("tables"), st.get("cells"), st.get("memos"), st.get("headers"), st.get("footnotes"),
            st.get("textboxes"), st.get("headings"), st.get("heading_source"), st.get("unknown_list_owners"),
            (js or {}).get("timing"))
        limit = 60 if p.stat().st_size > 10_000_000 else 10
        check("E1", "%s inspect (≤%d초, 누락 없음)" % (p.name, limit),
              code == 0 and secs <= limit and js is not None and js.get("coverage_mismatch") == {},
              (code, secs, (js or {}).get("coverage_mismatch")), secs, note)
        check("E2", "%s 격자 불일치 0" % p.name, st.get("grid_bad_tables") == 0, st.get("grid_bad_tables"))
        check("E1", "%s 제목 문단 1개 이상" % p.name, (st.get("headings") or 0) > 0,
              (st.get("headings"), st.get("heading_source")))
    after = snapshot()
    check("E1", "원본 템플릿 불변 (해시)", all(sha(TPL / n) == h for n, h in hashes.items()), "%d개" % len(hashes))
    check("E1", "원본·스킬·프로젝트 최상위·시험 폴더에 새 파일 없음", not (after - before),
          sorted(display_path(x) for x in after - before)[:5])
    check("E1", "%TEMP% Hwp*.tmp 잔존 0", temp_residue() == tmp0, len(set(temp_residue()) - set(tmp0)))


# ------------------------------------------------------------------ E3~E5 쓰기 (합성 DRM 문서)

FILL = {"SYN_FIELD_A": "E3 첫 줄\nE3 둘째 줄", "SYN_CELL_02": "E3_CELL"}
REPL = {"SYN_P2": "E4_BODY", "SYN_A_R1C1": "E4_CELL", "SYN_N_R0C0": "E4_NESTED", "SYN_HEADER": "E4_HEAD",
        "SYN_FOOTER": "E4_FOOT", "SYN_FOOTNOTE": "E4_FN", "SYN_MEMO_TEXT": "E4_MEMO", "SYN_FIELD_A_VALUE": "E4_FIELDVAL"}


def mapmd(name, obj):
    p = WORK / name
    p.write_text("# 시험 입력 (%s)\n\n```json\n%s\n```\n" % (name, json.dumps(obj, ensure_ascii=False, indent=1)),
                 encoding="utf-8")
    return p


def e3_e5():
    if not SYN.exists() or hs.head_kind(SYN) != "DOCURAY":
        skip("E3", "합성 DRM 문서", "_drmtest/syn_fixture.hwpx 없음/평문 — 같은 backend의 dev/capture_hwpml.py --help로 합성 문서 준비 방법 확인")
        return
    syn_hash = sha(SYN)
    code, out, secs, js = cli("E3_fields", "fields", SYN, "--md-dir", MD, "--json")
    names = sorted("%s:%s" % (r["name"], r["kind"]) for r in (js or {}).get("input", []))
    check("E3", "필드 목록 = 누름틀 1 + 셀 1", code == 0 and set(names) == {"SYN_CELL_02:cell", "SYN_FIELD_A:clickhere"},
          names, secs, "한/글 목록 %s" % (js or {}).get("com"))

    m1 = mapmd("e3_fill_missing.md", dict(FILL, E3_NO_SUCH="x"))
    code, out, secs, js = cli("E3_fill_missing", "fill", SYN, "--map", m1, "--out", WORK / "e3_missing.hwpx", "--force", "--json")
    r = (js or {}).get("fill", {})
    check("E3", "없는 키 → 종료코드 1 + 보고", code == 1 and r.get("missing") == ["E3_NO_SUCH"], (code, r.get("missing")), secs)

    m2 = mapmd("e3_fill.md", FILL)
    code, out, secs, js = cli("E3_fill", "fill", SYN, "--map", m2, "--out", WORK / "e3_ok.hwpx", "--force", "--json")
    r, sv = (js or {}).get("fill", {}), (js or {}).get("save", {})
    check("E3", "채우기 100% 재확인 (여러 줄 포함)", code == 0 and sorted(r.get("filled", [])) == sorted(FILL)
          and not r.get("mismatch"), (code, r.get("mismatch")), secs)
    check("E5", "fill 저장 - 선두 DOCURAY · HWPX 다시 열기 · 다시 연 뒤 값 유지",
          sv.get("head") == "DOCURAY" and sv.get("reopen") is True and not sv.get("after_reopen_mismatch"),
          (sv.get("head"), sv.get("reopen"), sv.get("after_reopen_mismatch")))
    code, out, secs, js = cli("E3_fields_after", "fields", WORK / "e3_ok.hwpx", "--md-dir", MD, "--json")
    vals = {r["name"]: r["values"] for r in (js or {}).get("input", [])}
    check("E3", "저장본을 새로 열어 읽은 값 일치", vals.get("SYN_FIELD_A") == ["E3 첫 줄\nE3 둘째 줄"]
          and vals.get("SYN_CELL_02") == ["E3_CELL"], vals)

    m3 = mapmd("e4_replace.md", REPL)
    code, out, secs, js = cli("E4_replace", "replace", SYN, "--map", m3, "--out", WORK / "e4_out.hwpx", "--force", "--json")
    rep = (js or {}).get("replace", {})
    for k in REPL:
        v = rep.get(k, {})
        where = ",".join(v.get("remaining_at", {}) or [])
        must = k in ("SYN_P2", "SYN_A_R1C1", "SYN_N_R0C0")
        line = "전 %s 후 %s 남음 %s %s" % (v.get("before"), v.get("after"), v.get("remaining"), where)
        if must:
            check("E4", "%s (본문·표) 잔존 0" % k, v.get("before", 0) > 0 and v.get("remaining") == 0, line)
        else:
            ROWS.append(("E4", "%s 바꾸기 범위 (기록)" % k, "INFO", line, "", "사각지대 표에 기록"))
            print("[E4] INFO %s %s" % (k, line))
    sv = (js or {}).get("save", {})
    check("E5", "replace 저장 - 선두 DOCURAY · 다시 열기", sv.get("head") == "DOCURAY" and sv.get("reopen") is True,
          (sv.get("head"), sv.get("reopen")))

    code, out, secs, _ = cli("E5_exists", "fill", SYN, "--map", m2, "--out", WORK / "e3_ok.hwpx")
    check("E5", "출력이 이미 있으면 --force 없이 중단(2)", code == 2, code)
    cp = WORK / "e5_copy.hwpx"
    if cp.exists():
        cp.unlink()
    for b in WORK.glob("e5_copy.hwpx*.bak"):
        b.unlink()
    shutil.copy2(SYN, cp)
    code, out, secs, js = cli("E5_overwrite", "fill", cp, "--map", m2, "--overwrite", "--json")
    baks = list(WORK.glob("e5_copy.hwpx*.bak"))
    check("E5", "--overwrite: .bak = 원본 바이트 · 결과 DOCURAY · 임시파일 없음",
          code == 0 and len(baks) == 1 and sha(baks[0]) == syn_hash and hs.head_kind(cp) == "DOCURAY"
          and not list(WORK.glob("*__hwpxdrm_tmp__*")), (code, len(baks), hs.head_kind(cp)), secs)
    check("E5", "합성 원본 해시 불변", sha(SYN) == syn_hash, "")


# ------------------------------------------------------------------ E6 안전 장치

def e6():
    if hs.hwp_pids():
        skip("E6", "실행 중 거부", "이미 한/글이 떠 있다 - 창을 닫고 다시")
    elif not HWP_EXE or not Path(HWP_EXE).exists():
        skip("E6", "실행 중 거부", "Hwp.exe 없음 — --hwp-exe 또는 HWP_EXE로 지정")
    else:
        before = hs.hwp_pids()
        proc = subprocess.Popen([HWP_EXE])
        mine = set()
        for _ in range(60):
            mine = hs.hwp_pids() - before
            if mine:
                break
            time.sleep(0.25)
        target = SYN if SYN.exists() else TPL / "SDP.hwpx"
        code, out, secs, _ = cli("E6_running", "verify", target)
        check("E6", "한/글 실행 중이면 중단(2)", code == 2, code, secs)
        for pid in mine:
            hs.kill_pid(pid)
        try:
            proc.kill()
        except Exception:
            pass
        wait_no_hwp()
    big = max(TPL.glob("*.hwpx"), key=lambda p: p.stat().st_size, default=None)
    if big is None:
        skip("E6", "시간초과", "큰 문서 없음")
        return
    code, out, secs, _ = cli("E6_timeout", "inspect", big, "--md-dir", MD, "--timeout", "1")
    check("E6", "--timeout 1 → 5 (%s)" % big.name, code == 5, code, secs)
    check("E6", "시간초과 뒤 Hwp.exe 남지 않음", wait_no_hwp(), sorted(hs.hwp_pids()))
    target = SYN if SYN.exists() else TPL / "SDP.hwpx"
    code, out, secs, _ = cli("E6_after", "verify", target)
    check("E6", "시간초과 직후 다음 실행 정상", code == 0, code, secs)
    code1, _, _, _ = cli("E6_back1", "verify", target)
    code2, _, secs, _ = cli("E6_back2", "verify", target)
    check("E6", "연달아 두 번 실행 (F-061)", (code1, code2) == (0, 0), (code1, code2), secs)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, help="작업 프로젝트(기본: AI_PROJECT_ROOT 또는 실행 프로젝트)")
    parser.add_argument("--hwp-exe", type=Path, help="한/글 실행파일(기본: HWP_EXE, PATH 또는 설치 폴더 탐색)")
    args = parser.parse_args(argv)
    try:
        configure_project(args.project_root, args.hwp_exe)
    except ValueError as exc:
        parser.error(str(exc))
    ROWS.clear()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    if hs.hwp_pids():
        print("한/글(Hwp.exe)이 실행 중이다. 창을 모두 닫고 다시 실행한다.")
        return 99
    WORK.mkdir(parents=True, exist_ok=True)
    t0 = datetime.datetime.now()
    e1_e2()
    e3_e5()
    e6()
    fails = sum(1 for r in ROWS if r[2] == "FAIL")
    md = ["# hwpx-drm 실측 E1~E6 요약", "",
          "- 실행: %s · %.0f초 · PASS %d / FAIL %d / SKIP %d / INFO %d" % (
              t0.isoformat(timespec="seconds"), (datetime.datetime.now() - t0).total_seconds(),
              sum(1 for r in ROWS if r[2] == "PASS"), fails, sum(1 for r in ROWS if r[2] == "SKIP"),
              sum(1 for r in ROWS if r[2] == "INFO")),
          "- 본문 없음: 숫자·위치 ID·합성 표지(SYN_/E3_/E4_)만. 명령별 실행 기록은 같은 폴더의 *.log.md", "",
          "| 단계 | 확인 | 판정 | 실제 | 초 | 비고 |", "|---|---|---|---|---|---|"]
    md += ["| %s |" % " | ".join(str(c).replace("|", "/") for c in r) for r in ROWS]
    (WORK / "E_summary.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("요약: %s  (FAIL %d)" % (WORK / "E_summary.md", fails))
    if not any(r[2] == "PASS" for r in ROWS):
        print("검증한 항목이 하나도 없다 (모두 건너뜀)")
        return 98
    return fails


if __name__ == "__main__":
    sys.exit(main())
