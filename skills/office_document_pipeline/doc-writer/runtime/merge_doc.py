#!/usr/bin/env python3
"""합치기 — 통합본(.hwpx)의 절(부분)을 따로 쓴 부분 문서로 바꿔 새 파일로 저장한다(drmHWP D-120, PoC P-168).

    python merge_doc.py <통합본.hwpx> --parts <부분 목록.json> --out <새 파일.hwpx> [--report <보고.md>] [--timeout 1800]
                        [--protection preserve|required]

부분 목록(.json, UTF-8):
  {"parts": [{"file": "output_docs/…/D5_MCC_xxxx.hwpx",          부분 문서(write 로 쓴 것 — 표지·목차 + 감싸는 제목 + 본문 + 꼬리 제목)
              "start": {"text": "유인헬기 시뮬레이터 조종석 콘솔 SW", "level": 2},   통합본에서 바꿀 범위의 첫 제목(글자·수준, 하나뿐)
              "end":   {"text": "수직이착륙무인기 시뮬레이터 SW", "level": 2} | null,  범위 끝(이 제목 앞까지, null = 문서 끝)
              "page_before": false}, …],                                         범위 첫 문단 앞 쪽 나눔
   "figure_frame": {"margin_lr": 25, "fit_width": 155, "caption_full": true}}   (선택, P-174) 합친 뒤 문서 전체 캡션 달린 본문
                                         그림에 개체 속성 바깥 여백 왼·오(mm — fit_width 폭을 넘지 않게)·캡션 '여백 부분까지 너비 확대'
                                         — 쓴 뒤 HWPML 대조(write_doc.frame_*)
   "cover_picture": {"file": 그림, "size": [mm, mm]}, "revision": {"title", "rows"}}   (선택, P-175) 통합본 앞부분 표지 그림 칸·
                                         제·개정 이력서 표 — 작성기 json 머리와 같은 키·같은 동작(front_edit), 부분보다 먼저
  부분 문서 안에서는 start 제목이 처음 나오는 곳부터, end 제목(꼬리 제목)이 처음 나오는 곳 앞까지가 넣을 내용이다 —
  그 앞(표지·이력·목차·감싸는 제목)과 꼬리 제목 뒤는 버린다.

한/글 단계(부분마다, 문서 차례대로 — PoC P-168 4차 실측과 같은 길):
  1) 범위 [a, b) 루트를 지운다 — 앞 문단(a-1) 끝 → b-1 끝 선택 후 Delete(머리말·꼬리말 조판이 지켜진다. 문단 처음부터 고르면
     머리말이 바뀌었다 — PoC 3차).
  2) a-1 끝에서 BreakPara 로 빈 문단을 만들고 부분 문서를 InsertFile(KeepSection 0 — P-052 PoC DRM 근거).
  3) 넣은 범위에서 꼬리 제목부터 끝까지, 그다음 앞(표지 ~ start 제목 앞)을 같은 방법으로 지운다.
  4) 남은 앞 문단(a-1)·넣은 마지막 문단이 지운 문단의 문단 모양을 받으므로(PoC 2차) 기대 스타일로 되돌린다.
  5) 넣은 범위의 '새 번호로 시작'(nwno — 부분 문서 첫 그림 앞)을 지운다 — 통합본 차례 번호가 이어지게.
  6) page_before 면 범위 첫 문단에 쪽 나눔(문단 모양 PagebreakBefore).
쓴 뒤 확인(어긋나면 저장하지 않는다 — 종료코드 1):
  루트 문단 전체(종류·스타일·글자) = 기대(원래 루트에서 범위마다 부분 내용으로 바꾼 것), 표 칸 글자 전체 = 기대,
  그림·표 캡션 번호 = 1..N 차례, 새 번호 조판 수 = 처음과 같음, 머리말·꼬리말 그대로, 기존 스타일 정의 그대로,
  DocuRay 저장·다시 열기·대상 바뀌지 않음.
종료코드: 0 성공 / 1 확인 실패·저장 실패 / 2 사전조건(부분 목록·파일·제목) / 3 평문 저장 / 4 열기 실패 / 5 시간초과 / 6 COM 없음
"""
import argparse
import datetime
import json
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _paths import project_root  # noqa: E402
ROOT = project_root(HERE)
import write_doc as wd          # noqa: E402
import insert_doc as idoc       # noqa: E402
import hwp_session as hs        # noqa: E402
import hwpx_api as api          # noqa: E402
import render_md as rm          # noqa: E402
import front_edit as fe         # noqa: E402

MAX_PARTS = 40


class SpecError(wd.SpecError):
    code = 2


# ------------------------------------------------------------------ 부분 목록 (한/글 없이 시험한다)

def load_parts(text):
    """부분 목록 json 글 → [{"file", "start", "end", "page_before"}]. 꼴이 틀리면 SpecError."""
    try:
        d = json.loads(text)
    except ValueError as e:
        raise SpecError("부분 목록 json 오류: %s" % e)
    parts = d.get("parts") if isinstance(d, dict) else None
    if not isinstance(parts, list) or not parts or len(parts) > MAX_PARTS:
        raise SpecError("부분 목록 parts 는 1~%d 개 목록이어야 한다" % MAX_PARTS)
    out = []
    for i, p in enumerate(parts):
        if not isinstance(p, dict) or not isinstance(p.get("file"), str) or not p["file"].lower().endswith(".hwpx"):
            raise SpecError("부분 %d: file 은 .hwpx 경로여야 한다" % i)
        if wd.outside(p["file"]):
            raise SpecError("부분 %d: file 은 저장소 안 상대 경로여야 한다: %r" % (i, p["file"]))
        for k in ("start", "end"):
            h = p.get(k)
            if k == "end" and h is None:
                continue
            if not (isinstance(h, dict) and isinstance(h.get("text"), str) and h["text"].strip()
                    and isinstance(h.get("level"), int) and 1 <= h["level"] <= 7):
                raise SpecError("부분 %d: %s 는 {text, level 1~7} 이어야 한다" % (i, k))
        out.append({"file": p["file"], "start": p["start"], "end": p.get("end"), "page_before": bool(p.get("page_before"))})
    return out


def heading_of(row, styles=None):
    """roots() 한 줄 → (수준, 공백 지운 글자) 또는 None."""
    kind, st, t = row
    g = wd.profiles.heading_pattern(styles or wd.STYLES).match(st or "")
    return (int(g.group(1)), t) if g and kind == "text" else None


def find_heading(rows, head, lo=0, hi=None, styles=None):
    want = (head["level"], wd._norm(head["text"]))
    hi = len(rows) if hi is None else hi
    return [i for i in range(lo, hi) if heading_of(rows[i], styles) == want]


def part_range(rows, p, styles=None):
    """통합본 루트에서 부분 범위 [a, b) — start·end 제목이 각각 하나여야 한다."""
    a = find_heading(rows, p["start"], styles=styles)
    if len(a) != 1:
        raise SpecError("통합본에서 시작 제목 %r(수준 %d)이 %d개" % (p["start"]["text"], p["start"]["level"], len(a)))
    a = a[0]
    if p["end"] is None:
        return a, len(rows)
    b = [i for i in find_heading(rows, p["end"], styles=styles) if i > a]
    if len(b) != 1:
        raise SpecError("통합본에서 시작 제목 뒤 끝 제목 %r(수준 %d)이 %d개" % (p["end"]["text"], p["end"]["level"], len(b)))
    return a, b[0]


def inserted_span(rows, a, added, p, styles=None):
    """넣은 범위 [a, a+added) 에서 넣을 내용 [first, last) — start 제목 첫 곳 ~ 꼬리(end) 제목 첫 곳(없으면 넣은 끝)."""
    st = find_heading(rows, p["start"], a, a + added, styles)
    if not st:
        raise SpecError("부분 문서에 시작 제목 %r 이 없다" % p["start"]["text"])
    first = st[0]
    last = a + added
    if p["end"] is not None:
        tl = find_heading(rows, p["end"], first + 1, a + added, styles)
        if not tl:
            raise SpecError("부분 문서에 꼬리 제목 %r 이 없다(부분 명세 끝에 다음 부분 첫 제목을 둔다)" % p["end"]["text"])
        last = tl[0]
    return first, last


def splice(seq, a, b, new):
    return list(seq[:a]) + list(new) + list(seq[b:])


def kind_count(rows, kind, lo, hi):
    return sum(1 for r in rows[lo:hi] if r[0] == kind)


def caption_order(caps):
    """captions() → 어긋난 곳 [(종류, 차례, 번호)] — 그림·표 번호가 각각 1..N 이어야 한다."""
    bad = []
    for kind in ("그림", "표"):
        nums = [n for g, n, _ in caps if g == kind]
        bad += [(kind, i + 1, n) for i, n in enumerate(nums) if n != i + 1][:3]
    return bad


def load_frame(text):
    """부분 목록 json 의 figure_frame(P-174 — 합친 뒤 문서 전체 캡션 달린 그림에 그림 틀) → dict 또는 None."""
    try:
        d = json.loads(text)
    except ValueError as e:
        raise SpecError("부분 목록 json 오류: %s" % e)
    try:
        return wd.check_frame(d.get("figure_frame") if isinstance(d, dict) else None, "부분 목록 figure_frame")
    except wd.SpecError as e:
        raise SpecError(str(e))


def load_front(text):
    """부분 목록 json 의 cover_picture·revision(P-175 — 앞부분 표지 그림·이력서 줄) → {키: 값}(없으면 {})."""
    try:
        d = json.loads(text)
    except ValueError as e:
        raise SpecError("부분 목록 json 오류: %s" % e)
    try:
        return fe.check(d if isinstance(d, dict) else {}, "부분 목록")
    except fe.SpecError as e:
        raise SpecError(str(e))


def front_end(rows, styles=None):
    """본문 첫 장 제목(수준 1 제목 첫 곳) 루트 — 그 앞이 앞부분. 없으면 SpecError."""
    for i, row in enumerate(rows):
        h = heading_of(row, styles)
        if h and h[0] == 1:
            return i
    raise SpecError("통합본에 수준 1 제목이 없다 — 앞부분을 정할 수 없다")


# ------------------------------------------------------------------ 한/글 단계

def rows_of(s, refresh=True):
    m = s.model(refresh=refresh)
    x = s.last_hwpml or ""
    return m, x, idoc.roots(m, idoc.root_styles(x))


def delete_roots(s, a, n):
    """루트 a 부터 n 개를 지운다 — 앞 문단(a-1) 끝 → a+n-1 끝 선택(PoC 2·4차: 머리말·꼬리말 그대로)."""
    if n <= 0:
        return
    if a < 1:
        raise SpecError("문서 첫 루트부터 지우는 길은 실측하지 않았다")
    idoc.move(s, a - 1)
    idoc.end_of_para(s)
    for _ in range(n):
        s.s.run("MoveSelNextParaBegin")
    s.s.run("MoveSelParaEnd")
    s.s.run("Delete")


def restore_styles(s, want, start):
    """루트 start.. 를 want[(종류, 스타일, 글자)] 스타일로 — 종류·글자가 같고 스타일만 다른 문단만. → 고친 [(루트, 전, 후)]."""
    m, _, r = rows_of(s)
    idx = wd.style_index(m)
    fixed = []
    for k, w in enumerate(want):
        i = start + k
        if i < len(r) and r[i][0] == w[0] and r[i][2] == w[2] and r[i][1] != w[1] and w[1] in idx:
            idoc.move(s, i)
            wd.apply_style_clean(s, idx, w[1], False, True)
            fixed.append((i, r[i][1], w[1]))
    return fixed


def newnum_ctrls(s):
    out, c = [], s.hwp.HeadCtrl
    while c:
        if c.CtrlID == "nwno":
            pos = c.GetAnchorPos(0)
            out.append((c, pos.Item("List"), pos.Item("Para")))
        c = c.Next
    return out


def merge_one(s, p, styles, log=print):
    """부분 하나 → 기록. rows 는 이 함수가 다시 읽는다."""
    rec = {"file": p["file"], "start": p["start"]["text"]}
    t0 = time.time()
    m0, x0, r0 = rows_of(s)
    a, b = part_range(r0, p, styles)
    rec["range"] = [a, b]
    n_nw = len(newnum_ctrls(s))
    delete_roots(s, a, b - a)
    _, _, r1 = rows_of(s)
    if r1[:a] != r0[:a] or r1[a:] != r0[b:]:
        raise api.EditFailed("범위를 지운 뒤 범위 밖이 달라졌다(루트 %d~%d)" % (a, b))
    idoc.move(s, a - 1)
    idoc.end_of_para(s)
    s.s.run("BreakPara")
    if not idoc.insert_file(s, ROOT / p["file"]):
        raise api.EditFailed("부분 문서 끼워 넣기 실패: %s" % p["file"])
    m2, x2, r2 = rows_of(s)
    added = len(r2) - len(r1)
    first, last = inserted_span(r2, a, added, p, styles)
    content = r2[first:last]
    tables2 = [[c["text"] for c in t["cells"]] for t in idoc.hp.top_tables(m2)]
    t_off = kind_count(r2, "table", 0, first)
    part_tables = tables2[t_off:t_off + kind_count(r2, "table", first, last)]
    delete_roots(s, last, a + added - last)          # 꼬리 제목 ~ 넣은 끝
    delete_roots(s, a, first - a)                    # 표지·감싸는 제목
    rec["style_fixed"] = restore_styles(s, [r0[a - 1]] + content, a - 1)
    removed = 0
    if len(newnum_ctrls(s)) > n_nw:
        for c, lst, para in newnum_ctrls(s):
            if lst == 0 and a <= para < a + len(content):
                s.hwp.DeleteCtrl(c)
                removed += 1
    rec["newnum_removed"] = removed
    if p["page_before"]:
        idoc.move(s, a)
        got = wd.para_items(s, {"PagebreakBefore": 1}, "merge_page")
        rec["page_before"] = got
    rec.update({"roots_old": b - a, "roots_new": len(content), "inserted_roots": added, "sec": round(time.time() - t0, 1)})
    log("부분 %s: 루트 %d~%d (%d → %d), %.1f초" % (p["start"]["text"], a, b, b - a, len(content), rec["sec"]))
    return rec, (a, b, content, part_tables)


def merge(s, target, parts, out, log=print, styles=None, protection="required", frame=None, front=None):
    styles = dict(styles or wd.STYLES)
    rec = {"target": str(target), "out": str(out), "ok": False, "parts": [], "warnings": []}
    s.open(target)
    m0, x0, r0 = rows_of(s, refresh=False)
    t0 = [[c["text"] for c in t["cells"]] for t in idoc.hp.top_tables(m0)]
    nw0 = idoc.count_newnum(x0)
    expect, etables = list(r0), list(t0)
    fplan, fdoc0 = {}, None
    if front:                                                  # 앞부분 표지 그림·이력서 줄(P-175) — 자리·꼴을 손대기 전에
        cp = front.get("cover_picture")
        if cp and not (ROOT / cp["file"]).is_file():
            raise SpecError("표지 그림 파일이 없다: %s" % cp["file"])
        fdoc0 = fe.read(x0)
        try:
            fplan = fe.locate(fdoc0, front, front_end(r0, styles))
        except fe.SpecError as e:
            raise SpecError(str(e))
        if "revision" in fplan:
            tb = [b for b in m0["body"] if b["type"] == "table"]
            if len(tb) != len(fdoc0["tables"]):
                raise SpecError("모델 최상위 표 %d개 ≠ HWPML %d개 — 이력서 표를 맞출 수 없다" % (len(tb), len(fdoc0["tables"])))
            tops = list(idoc.hp.top_tables(m0))
            k = [i for i, t in enumerate(tops) if t["id"] == tb[fplan["revision"]]["id"]][0]
            etables[k] = [fplan["want"].get((c["row"], c["col"]), c["text"]) for c in tops[k]["cells"]]
    old = wd.msgbox_mode(s, wd.MSGBOX_YES)
    try:
        if fplan:
            rec["front_edit"] = fe.apply(s, front, fplan, ROOT, wd.style_index(s.model(refresh=True)), wd.apply_style,
                                         wd.insert_text, wd.insert_cell_picture, log)
        for p in parts:
            pr, (a, b, content, ptables) = merge_one(s, p, styles, log)
            tb = kind_count(expect, "table", 0, a)
            etables = splice(etables, tb, tb + kind_count(expect, "table", a, b), ptables)
            expect = splice(expect, a, b, content)
            rec["parts"].append(pr)
        if frame:                                              # 그림 틀(P-174) — 문서 전체 캡션 달린 본문 그림
            rec["figure_frame"] = wd.frame_pictures(s, frame, -1, log)
            log("그림 틀: 대상 %d · 입힘 %d · 같음 %d · 여백 줄임 %d · 실패 %d" % (
                rec["figure_frame"]["targets"], rec["figure_frame"]["done"], rec["figure_frame"]["skipped"],
                rec["figure_frame"]["reduced"], len(rec["figure_frame"]["failed"])))
    finally:
        if old is not None:
            wd.msgbox_mode(s, old)
    m, x, r = rows_of(s)
    problems = []
    if fplan:                                                  # 표지 그림·이력서 줄 대조(P-175)
        fe_bad = fe.check_doc(x, fplan, front, fdoc0)
        rec["front_edit"]["mismatch"] = fe_bad[:20]
        if fe_bad:
            problems.append("앞부분 고치기(표지 그림·이력서)가 기대와 다르다 %s" % fe_bad[:3])
    if frame:
        fr = rec["figure_frame"]
        fr["checked"], fr_bad = wd.frame_check(x, frame)
        fr["mismatch"] = fr_bad[:20]
        if fr["error"] or fr_bad:
            problems.append("그림 틀이 기대와 다르다 — %s %s" % (fr["error"] or "%d곳" % len(fr_bad), (fr["failed"] or fr_bad)[:2]))
    if r != expect:
        d = [(i, e, g) for i, (e, g) in enumerate(zip(expect, r)) if e != g]
        problems.append("루트 문단이 기대와 다르다(수 %d/%d, 다른 곳 %d, 첫 곳 %r)" % (len(r), len(expect), len(d), d[:1]))
    tt = [[c["text"] for c in t["cells"]] for t in idoc.hp.top_tables(m)]
    if tt != etables:
        problems.append("표 칸 글자가 기대와 다르다(표 %d/%d)" % (len(tt), len(etables)))
    bad = caption_order(idoc.captions(m))
    if bad:
        problems.append("캡션 번호 차례가 어긋났다: %r" % bad)
    nw = idoc.count_newnum(x)
    if nw != nw0:
        problems.append("새 번호 조판 수 %d → %d" % (nw0, nw))
    for kk in ("headers", "footers"):
        if [h.get("text") for h in m[kk]] != [h.get("text") for h in m0[kk]]:
            problems.append("%s 가 바뀌었다" % ("머리말" if kk == "headers" else "꼬리말"))
    sc = wd.styles_changed(m0, m)
    if [n for n in sc if not n.startswith("+")]:
        problems.append("기존 스타일 정의가 바뀌었다: %s" % [n for n in sc if not n.startswith("+")])
    if [n for n in sc if n.startswith("+")]:
        rec["warnings"].append("스타일이 더해졌다(부분 문서 스타일): %s" % [n[1:] for n in sc if n.startswith("+")])
    rec["check"] = {"roots": [len(r0), len(r)], "tables": [len(t0), len(tt)], "captions": len(idoc.captions(m)),
                    "newnum": [nw0, nw]}
    if problems:
        rec["error"] = "; ".join(problems)
        return rec
    try:
        sv = s.save(out=out, protection=protection)
    except api.PlaintextSaved as e:
        rec["save"] = e.rec
        rec["error"] = "DRM 미적용으로 저장됐다(%s) — 반출 금지: %s" % (e.rec.get("head"), out)
        rec["code"] = 3
        return rec
    rec["save"] = {k: sv.get(k) for k in ("out", "head", "protected", "reopen", "source_unchanged")}
    if not sv.get("reopen") or sv.get("source_unchanged") is False:
        bad = Path(out).with_name(Path(out).stem + ".unverified.hwpx")
        try:
            Path(out).replace(bad)
            rec["save"]["moved_to"] = str(bad)
        except OSError as e:
            rec["save"]["move_error"] = str(e)
        rec["error"] = "저장 확인 실패 %s" % rec["save"]
        return rec
    rec["ok"] = True
    return rec


def write_report(rec, path, started):
    md = ["# 합치기 보고", "",
          "- 실행: %s · `doc-writer/runtime/merge_doc.py`" % started.isoformat(timespec="seconds"),
          "- 대상 `%s` → 출력 `%s` · 결과 **%s**" % (rec.get("target"), rec.get("out"),
                                               "OK" if rec.get("ok") else "FAIL: " + rm.esc(rec.get("error", ""))),
          "- 부분 %d개" % len(rec.get("parts") or []), ""]
    if rec.get("warnings"):
        md += ["## 경고", ""] + ["- %s" % rm.esc(w) for w in rec["warnings"]] + [""]
    md += ["## 자세히 (JSON)", "", "```json", json.dumps(rec, ensure_ascii=False, indent=1, default=str), "```", ""]
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(md), encoding="utf-8")
    return path


def build_parser():
    ap = argparse.ArgumentParser(description="통합본의 절을 부분 문서로 바꿔 새 파일로(.hwpx)")
    ap.add_argument("target")
    ap.add_argument("--project-root", help="작업 프로젝트(기본: AI_PROJECT_ROOT 또는 실행 프로젝트)")
    ap.add_argument("--parts", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--report")
    ap.add_argument("--timeout", type=int, default=1800)
    ap.add_argument("--profile", default="technical-report")
    ap.add_argument("--protection", choices=("preserve", "required"), default="required")
    return ap


def main(argv=None):
    global ROOT
    from _console import configure_console
    configure_console()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    args = build_parser().parse_args(argv)
    if args.project_root:
        ROOT = project_root(HERE, explicit=args.project_root)
        wd.ROOT = ROOT
        idoc.ROOT = ROOT
    started = datetime.datetime.now()
    target, out = (ROOT / args.target).resolve(), (ROOT / args.out).resolve()
    report = ROOT / args.report if args.report else out.with_name(out.stem + ".merge_report.md")
    rec = {"target": str(target), "out": str(out), "ok": False,
           "error": "실행 중 — 이 보고가 남았으면 끝나지 않았다(콘솔의 오류를 본다)"}
    write_report(rec, report, started)
    code = 2
    try:
        if not target.is_file():
            raise SpecError("대상이 없다: %s" % target)
        if out.suffix.lower() != ".hwpx" or out == target:
            raise SpecError("출력은 대상과 다른 .hwpx 여야 한다: %s" % out)
        if out.exists():
            raise SpecError("출력 파일이 이미 있다 — 덮어쓰지 않는다: %s" % out)
        try:
            ptext = (ROOT / args.parts).read_bytes().decode("utf-8-sig")
            parts, frame, front = load_parts(ptext), load_frame(ptext), load_front(ptext)
        except (OSError, UnicodeDecodeError) as e:
            raise SpecError("부분 목록을 읽지 못했다(UTF-8): %s" % e)
        for p in parts:
            if not (ROOT / p["file"]).is_file():
                raise SpecError("부분 문서가 없다: %s" % p["file"])
        try:
            selected_styles = wd.profiles.resolve_styles(args.profile, root=ROOT)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise SpecError("프로파일을 읽지 못했다: %s" % exc) from exc
        rec.pop("error")
        with api.HwpxSession(timeout=args.timeout, log=print) as s:
            rec = merge(s, target, parts, out, log=print, styles=selected_styles, protection=args.protection, frame=frame,
                        front=front)
            code = 0 if rec["ok"] else rec.get("code", 1)
    except hs.HwpError as e:
        rec["error"] = "%s: %s" % (type(e).__name__, e)
        code = e.code
    print("%s — %s" % ("OK" if rec.get("ok") else "FAIL", rec.get("error", rec.get("out"))))
    print("보고: %s" % write_report(rec, report, started))
    return code


if __name__ == "__main__":
    sys.exit(main())
