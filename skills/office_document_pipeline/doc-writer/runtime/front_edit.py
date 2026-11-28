#!/usr/bin/env python3
"""앞부분 고치기(drmHWP P-175·P-177) — 표지 그림·제·개정 이력서 줄. 작성기(write_doc — 명세 json 머리)와 합치기(merge_doc —
부분 목록 json)가 같은 키로 부른다. 앞부분 = 본문 첫 장 제목 앞 최상위 문단.

  cover_picture {"file": "그림 경로(저장소 안 상대)", "size": [가로 mm, 세로 mm]}
      → 앞부분 첫 표(1×1 표지 그림 칸 — 공통 템플릿 s0.t0)에 그림을 넣고 칸 문단을 가운데로. 칸에 글자·그림이 이미 있으면
        명세 오류(겹쳐 넣지 않는다 — 표지 칸이 빈 템플릿·지난 판에서).
  revision {"title": "제·개정 이력서", "rows": [[일자, 버전, 개정내용, 관련근거], …]}
      → 앞부분에서 title 문단 뒤 첫 표의 제목 줄(첫 줄) 아래를 차례로 rows 로 채우고(칸 글자를 지우고 넣는다) 남은 줄 칸은
        비운다. 줄마다 칸 수 = 표 열 수, 줄 수 ≤ 표 줄 수 − 1(줄을 더하지 않는다), 합친 칸이 있는 표는 받지 않는다. 칸 서식 =
        그 열 기준 칸(첫 데이터 줄, 비었으면 그 열에서 글자가 있는 첫 칸)의 스타일 + 직접 서식(문단 모양·글자 모양 — P-175 '일자
        양식은 Ver 1.0 과 같게': 스타일만 옮기면 기준 칸의 직접 서식이 사라진다, r8 실측). 글자가 이미 같은 기준 칸은 건드리지 않는다.
        칸 글자의 줄바꿈('\\n')은 칸 안 문단 나눔. 빈 값은 빈 칸.
한/글 단계(표 칸 들어가기는 P-132 probe9 실측과 같은 길): 조판 개체 목록(HeadCtrl)의 본문 표(목록 0) 차례 = HWPML 최상위 표
차례(수가 다르면 하지 않는다) → SetPosBySet(GetAnchorPos) → FindCtrl → ShapeObjTableSelCell → Cancel(첫 칸, GetPos 목록 ≠ 0) →
TableColPageUp·TableColBegin → TableLowerCell·TableRightCell → 칸 글자 지우기(MoveListBegin → MoveSelListEnd → Delete) → 스타일 →
기준 칸에서 읽어 둔 문단 모양·글자 모양(ParaShape·CharShape) → 글자. 표지는 InsertPicture(칸 그림과 같은 호출 — 글자처럼 취급) → ParagraphShapeAlignCenter. 끝나면 본문 목록으로 나온다.
쓴 뒤 HWPML 대조(check — 어긋나면 저장하지 않는다): 이력서 칸 글자·스타일·문단 모양·글자 모양 = 기준 칸, 표지 칸 그림 1개(크기 ±1 mm)·그림 문단 가운데.
"""
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import hwp_session as hs        # noqa: E402
import hwpml_parse as hp        # noqa: E402
import hwpx_api as api          # noqa: E402
import table_style as ts        # noqa: E402

KEYS = ("cover_picture", "revision")
REV_TITLE = "제·개정 이력서"
PIC_EXT = (".png", ".jpg", ".jpeg", ".bmp", ".gif", ".wmf", ".emf", ".tif", ".tiff")
MAX_ROWS = 40
MM = 283.465                    # HWPUNIT / mm
SIZE_TOL_MM = 1.0
NO_SHAPE = ((), ())                                          # 정의가 없는 모양 = 속성·하위 요소 없는 모양
BORDER_REFS = ("BorderFill", "BorderFillId")                   # 모양 정의 안 테두리/배경 정의 번호
CHARMAP = hp.INLINE_CHARS                                      # CHAR 안 특수 글자(hwpml_parse 와 같은 꼴)


class SpecError(api.MapError):
    code = 2


class FrontEditError(api.EditFailed):
    pass


def _norm(t):
    return re.sub(r"\s+", "", t or "")


def _outside(p):
    q = Path(p)
    return q.is_absolute() or ".." in q.parts or bool(re.match(r"^[A-Za-z]:", p))


# ------------------------------------------------------------------ 명세 꼴 (한/글 없이 시험한다)

def check(meta, where="명세 머리"):
    """meta(json 머리 또는 부분 목록)의 cover_picture·revision 꼴 → {키: 값}(있는 것만). 틀리면 SpecError."""
    out = {}
    cp = meta.get("cover_picture") if isinstance(meta, dict) else None
    if cp is not None:
        if not isinstance(cp, dict) or set(cp) - {"file", "size"} or not isinstance(cp.get("file"), str) \
                or not cp["file"].strip():
            raise SpecError("%s cover_picture 는 {file: 그림 경로, size: [가로 mm, 세로 mm]} 이어야 한다: %r" % (where, cp))
        if _outside(cp["file"]) or Path(cp["file"]).suffix.lower() not in PIC_EXT:
            raise SpecError("%s cover_picture.file 은 저장소 안 상대 경로의 그림(%s)이어야 한다: %r"
                            % (where, " ".join(PIC_EXT), cp["file"]))
        sz = cp.get("size")
        if not (isinstance(sz, list) and len(sz) == 2
                and all(not isinstance(v, bool) and isinstance(v, (int, float)) and 5 <= v <= 300 for v in sz)):
            raise SpecError("%s cover_picture.size 는 [가로, 세로] 5~300 mm 여야 한다: %r" % (where, sz))
        out["cover_picture"] = {"file": cp["file"], "size": [float(v) for v in sz]}
    rv = meta.get("revision") if isinstance(meta, dict) else None
    if rv is not None:
        if not isinstance(rv, dict) or set(rv) - {"title", "rows"}:
            raise SpecError("%s revision 은 {title: 표 앞 문단 글자, rows: [[칸, …], …]} 이어야 한다: %r" % (where, rv))
        title = rv.get("title", REV_TITLE)
        if not isinstance(title, str) or not _norm(title):
            raise SpecError("%s revision.title 은 글자여야 한다: %r" % (where, title))
        rows = rv.get("rows")
        if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_ROWS \
                or not all(isinstance(r, list) and r and all(isinstance(c, str) for c in r) for r in rows):
            raise SpecError("%s revision.rows 는 글자 칸 목록 1~%d줄이어야 한다: %r" % (where, MAX_ROWS, rows))
        if len({len(r) for r in rows}) != 1:
            raise SpecError("%s revision.rows 의 줄마다 칸 수가 같아야 한다: %s" % (where, [len(r) for r in rows]))
        for r in rows:
            for c in r:
                if re.search(r"\{\{[^{}]+\}\}", c):
                    raise SpecError("%s revision 칸에 {{키}} 를 쓰지 않는다: %r" % (where, c))
                if "\t" in c or "\r" in c:
                    raise SpecError("%s revision 칸에 탭·CR 을 쓰지 않는다: %r" % (where, c))
        out["revision"] = {"title": title, "rows": [list(r) for r in rows]}
    return out


# ------------------------------------------------------------------ HWPML 읽기 (한/글 없이 시험한다)

def _root(x):
    x, _ = hp.clean(x)
    return ET.fromstring(re.sub("^﻿?\\s*<\\?xml[^>]*\\?>", "", x, count=1))


def _ptext(p):
    """문단 자신의 글자(TEXT > CHAR — 문단 안 표·개체 속 글자는 빼고)."""
    out = []
    for t in p.findall("TEXT"):
        for c in t.findall("CHAR"):
            out.append(c.text or "")
            for e in c:
                out.append(CHARMAP.get(e.tag, "") + (e.tail or ""))
    return "".join(out)


def _sig(el, fills=None):
    """모양 정의(PARASHAPE·CHARSHAPE) → 번호(Id)를 뺀 내용 — 저장하면 번호가 바뀌므로 내용으로 견준다. 테두리/배경 번호는 보이는
    선·배경(table_style.border_fills — 색 없는 배경은 '없음')으로 푼다: 한/글이 문단 모양을 다시 입히면 같은 모양의 다른 번호가
    된다(r9 실측 PARABORDER 2≠1). 실제 선·배경이 다르면 여전히 다르다."""
    fills = fills or {}
    return (tuple(sorted((k, fills.get(v, v) if k in BORDER_REFS else v) for k, v in el.attrib.items() if k != "Id")),
            tuple(sorted((e.tag, _sig(e, fills)) for e in el)))


def _chars(p, cshape):
    """문단에서 글자가 있는 TEXT 의 글자 모양 내용(차례, 겹침 없이). 정의가 없는 번호(흉내 문서 — 굵은 칸을 쓰면 빈 정의가 생긴다)는
    빈 모양(NO_SHAPE)으로 본다 — 실제 한/글 문서는 정의가 늘 있어 다른 모양을 같게 보지 않는다(drmHWP P-195)."""
    out = []
    for t in p.findall("TEXT"):
        if "".join("".join(ch.itertext()) for ch in t.findall("CHAR")).strip():
            v = cshape.get(t.get("CharShape"), NO_SHAPE)
            if v not in out:
                out.append(v)
    return out


def _size(el):
    sz = el.find("SHAPEOBJECT/SIZE")
    w = h = None
    if sz is not None and (sz.get("Width") or "").isdigit():
        w, h = int(sz.get("Width")), int(sz.get("Height") or 0)
    else:
        sc = el.find("SHAPECOMPONENT")
        if sc is not None and (sc.get("CurWidth") or "").isdigit():
            w, h = int(sc.get("CurWidth")), int(sc.get("CurHeight") or 0)
    return None if w is None else [round(w / MM, 1), round(h / MM, 1)]


def read(x):
    """HWPML → {"paras": [(최상위 문단 차례, 글자)], "tables": [표 — 최상위 문단(BODY > SECTION > P > TEXT > TABLE) 차례]}.
    표 = {"para", "rows", "cols", "merged", "cells": {(r, c): [칸 문단 {"text", "style", "align", "pictures": [[mm, mm]]}]}}."""
    root = _root(x)
    styles = {s.get("Id"): s.get("Name") for s in root.iter("STYLE")}
    aligns = {p.get("Id"): p.get("Align") for p in root.iter("PARASHAPE")}
    fills = {k: json.dumps(v, ensure_ascii=False, sort_keys=True) for k, v in ts.border_fills(root).items()}
    pshape = {p.get("Id"): _sig(p, fills) for p in root.iter("PARASHAPE")}
    cshape = {p.get("Id"): _sig(p, fills) for p in root.iter("CHARSHAPE")}
    paras, tables, k = [], [], -1
    body = root.find("BODY")
    for sec in body.findall("SECTION") if body is not None else []:
        for p in sec.findall("P"):
            k += 1
            paras.append((k, _ptext(p)))
            for t in p.findall("TEXT"):
                for e in t:
                    if e.tag != "TABLE":
                        continue
                    cells, merged = {}, False
                    for row in e.findall("ROW"):
                        for cell in row.findall("CELL"):
                            r, c = int(cell.get("RowAddr", 0)), int(cell.get("ColAddr", 0))
                            merged = merged or cell.get("RowSpan", "1") != "1" or cell.get("ColSpan", "1") != "1"
                            pl = cell.find("PARALIST")
                            cells[(r, c)] = [{"text": _ptext(cp), "style": styles.get(cp.get("Style")),
                                              "align": aligns.get(cp.get("ParaShape")) or "Justify",
                                              "para": pshape.get(cp.get("ParaShape"), NO_SHAPE), "char": _chars(cp, cshape),
                                              "pictures": [_size(g) for g in cp.iter("PICTURE")]}
                                             for cp in (pl.findall("P") if pl is not None else [])]
                    tables.append({"para": k, "rows": int(e.get("RowCount", 0)), "cols": int(e.get("ColCount", 0)),
                                   "merged": merged, "cells": cells, "size": _size(e)})
    return {"paras": paras, "tables": tables}


def cell_text(paras):
    return "\n".join(p["text"] for p in paras)


def cell_pictures(paras):
    return [s for p in paras for s in p["pictures"]]


def locate(doc, edits, front_end):
    """앞부분(최상위 문단 < front_end)에서 고칠 표 → {"cover": 표 차례, "revision": 표 차례} + 칸 스타일 계획. 못 찾거나 꼴이
    맞지 않으면 SpecError — 한/글로 손대기 전에."""
    front = [i for i, t in enumerate(doc["tables"]) if t["para"] < front_end]
    plan = {}
    if "cover_picture" in edits:
        if not front:
            raise SpecError("앞부분에 표가 없다 — 표지 그림 칸(1×1 표)이 있어야 한다")
        i = front[0]
        t = doc["tables"][i]
        if (t["rows"], t["cols"]) != (1, 1):
            raise SpecError("앞부분 첫 표가 1×1 표지 그림 칸이 아니다(%d×%d)" % (t["rows"], t["cols"]))
        paras = t["cells"].get((0, 0)) or []
        if _norm(cell_text(paras)) or cell_pictures(paras):
            raise SpecError("표지 그림 칸이 비어 있지 않다(글자 %r · 그림 %d) — 겹쳐 넣지 않는다"
                            % (cell_text(paras)[:20], len(cell_pictures(paras))))
        plan["cover"] = i
    if "revision" in edits:
        rv = edits["revision"]
        heads = [k for k, t in doc["paras"] if k < front_end and _norm(t) == _norm(rv["title"])]
        if len(heads) != 1:
            raise SpecError("앞부분에 이력서 제목 %r 문단이 %d개(하나여야 한다)" % (rv["title"], len(heads)))
        after = [i for i in front if doc["tables"][i]["para"] >= heads[0]]
        if not after:
            raise SpecError("이력서 제목 %r 뒤 앞부분에 표가 없다" % rv["title"])
        i = after[0]
        t = doc["tables"][i]
        if t["merged"]:
            raise SpecError("이력서 표에 합친 칸이 있다 — 받지 않는다")
        ncol = len(rv["rows"][0])
        if ncol != t["cols"]:
            raise SpecError("이력서 줄의 칸 수 %d ≠ 표 열 수 %d" % (ncol, t["cols"]))
        if len(rv["rows"]) > t["rows"] - 1:
            raise SpecError("이력서 줄 %d개 > 표의 데이터 줄 %d개 — 줄을 더하지 않는다(템플릿 표를 늘린다)"
                            % (len(rv["rows"]), t["rows"] - 1))
        col_style, ref = [], {}
        for c in range(t["cols"]):
            full = [r for r in range(1, t["rows"]) if _norm(cell_text(t["cells"].get((r, c)) or []))]
            if full:                                           # 기준 칸 = 그 열에서 글자가 있는 첫 데이터 칸(보통 첫 줄)
                ref[c] = full[0]
                col_style.append([p["style"] for p in t["cells"][(full[0], c)] if _norm(p["text"])][0])
            else:
                col_style.append(([p["style"] for p in t["cells"].get((1, c)) or []] or [None])[0])
        plan["ref"] = ref
        plan["revision"] = i
        plan["col_style"] = col_style
        plan["want"] = {(r, c): (rv["rows"][r - 1][c] if r - 1 < len(rv["rows"]) else "")
                        for r in range(1, t["rows"]) for c in range(t["cols"])}
        plan["keep"] = {(r, c) for c, r in ref.items()         # 글자가 이미 같은 기준 칸 — 건드리지 않는다
                        if cell_text(t["cells"][(r, c)]) == plan["want"][(r, c)]}
    return plan


def expected_cells(doc, plan):
    """이력서 표의 칸 → 기대 글자 {(r, c): 글자} — 제목 줄은 그대로."""
    if "revision" not in plan:
        return {}
    t = doc["tables"][plan["revision"]]
    out = {k: cell_text(v) for k, v in t["cells"].items()}
    out.update(plan["want"])
    return out


def check_doc(x, plan, edits, doc0):
    """쓴 뒤 대조 → 어긋남 목록(글). doc0 = 쓰기 전 read — 표 차례(앞부분 표는 본문 쓰기로 차례가 바뀌지 않는다)."""
    doc = read(x)
    bad = []
    if "cover" in plan:
        t = doc["tables"][plan["cover"]] if plan["cover"] < len(doc["tables"]) else None
        paras = (t or {}).get("cells", {}).get((0, 0)) or []
        pics = cell_pictures(paras)
        want = edits["cover_picture"]["size"]
        if len(pics) != 1:
            bad.append("표지 칸 그림 %d개(1개여야 한다)" % len(pics))
        elif pics[0] is None or any(abs(a - b) > SIZE_TOL_MM for a, b in zip(pics[0], want)):
            bad.append("표지 그림 크기 %s ≠ %s mm" % (pics[0], want))
        al = [p["align"] for p in paras if p["pictures"]]
        if al and al != ["Center"]:
            bad.append("표지 그림 문단 정렬 %s(가운데여야 한다)" % al)
    if "revision" in plan:
        t = doc["tables"][plan["revision"]] if plan["revision"] < len(doc["tables"]) else None
        if t is None:
            bad.append("이력서 표가 없다")
        else:
            want = expected_cells(doc0, plan)
            for (r, c), w in sorted(want.items()):
                paras = t["cells"].get((r, c)) or []
                got = cell_text(paras)
                if _visible(got) != _visible(w):
                    bad.append("이력서 r%dc%d 글자 %r ≠ %r" % (r, c, got[:30], w[:30]))
                elif r >= 1 and _norm(w) and plan["col_style"][c] and \
                        any(p["style"] != plan["col_style"][c] for p in paras if _norm(p["text"])):
                    bad.append("이력서 r%dc%d 스타일 %s ≠ %s" % (r, c, [p["style"] for p in paras], plan["col_style"][c]))
                elif r >= 1 and _norm(w) and c in plan["ref"]:  # 직접 서식까지 쓰기 전 기준 칸과 같아야 한다
                    src = [p for p in doc0["tables"][plan["revision"]]["cells"][(plan["ref"][c], c)] if _norm(p["text"])][0]
                    for p in paras:
                        if not _norm(p["text"]):
                            continue
                        for key, what in (("para", "문단 모양"), ("char", "글자 모양")):
                            if p[key] != src[key]:
                                bad.append("이력서 r%dc%d %s이 기준 칸 r%d 과 다르다: %s" % (
                                    r, c, what, plan["ref"][c], _sig_diff(p[key], src[key])))
    return bad


def _sig_diff(a, b):
    """모양 내용 둘의 차이(보고용 짧은 글)."""
    def flat(v, pre=""):
        if isinstance(v, list):
            return flat(v[0], pre) if v else {}
        if not v:
            return {}
        d = {pre + k: x for k, x in v[0]}
        for tag, sub in v[1]:
            d[pre + tag] = "있음"
            d.update(flat(sub, pre + tag + "."))
        return d
    x, y = flat(a), flat(b)
    return ["%s %s≠%s" % (k, x.get(k), y.get(k)) for k in sorted(set(x) | set(y)) if x.get(k) != y.get(k)][:6]


def _visible(t):
    return "\n".join(x for x in (t or "").split("\n") if x.strip())


# ------------------------------------------------------------------ 한/글 단계

def body_table_ctrls(s):
    """조판 개체 목록에서 본문(목록 0) 표 → [개체] (문서 차례)."""
    out, c = [], s.s.call("HeadCtrl", lambda: s.hwp.HeadCtrl)
    while c is not None:
        if c.CtrlID == "tbl":
            try:
                lst = c.GetAnchorPos(0).Item("List")
            except Exception:                                  # pywin32 com_error — 본문으로 보지 않는다
                lst = None
            if lst == 0:
                out.append(c)
        c = c.Next
    return out


def enter_table(s, ctrl):
    """표 첫 칸으로(P-132 probe9 실측 길) — 못 들어가면 FrontEditError."""
    h = s.hwp
    s.s.call("SetPosBySet", h.SetPosBySet, ctrl.GetAnchorPos(0))
    if not s.s.call("FindCtrl", h.FindCtrl):
        raise FrontEditError("표를 고르지 못했다(FindCtrl)")
    s.s.run("ShapeObjTableSelCell")
    s.s.run("Cancel")
    try:
        pos = s.s.call("GetPos", lambda: h.GetPos())
    except hs.TimeoutKilled:
        raise
    except Exception:
        pos = None
    if pos is None or tuple(pos)[0] == 0:
        raise FrontEditError("표 칸으로 들어가지 못했다(GetPos %s)" % (pos,))


def goto_cell(s, r, c):
    for a in ["TableColPageUp", "TableColBegin"] + ["TableLowerCell"] * r + ["TableRightCell"] * c:
        s.s.run(a)


def get_shapes(s):
    """캐럿 자리 (문단 모양, 글자 모양) 묶음(ParameterSet) — 이 뒤 캐럿을 옮겨도 값은 그대로라고 본다(쓴 뒤 대조가 잡는다)."""
    s.s.run("MoveListBegin")
    s.s.run("MoveRight")                                       # 첫 글자 뒤 — 그 글자의 글자 모양
    return s.s.call("ParaShape:get", lambda: s.hwp.ParaShape), s.s.call("CharShape:get", lambda: s.hwp.CharShape)


def set_shapes(s, shapes):
    def fn():
        s.hwp.ParaShape = shapes[0]
        s.hwp.CharShape = shapes[1]
        return True
    s.s.call("ParaShape·CharShape:set", fn)


def clear_cell(s):
    s.s.run("MoveListBegin")
    s.s.run("MoveSelListEnd")
    s.s.run("Delete")


def leave(s):
    if not s.s.call("MovePos", s.hwp.MovePos, 0, 0, 0):        # 본문 목록 첫 문단으로 나온다
        raise FrontEditError("본문으로 나오지 못했다(MovePos)")


def apply(s, edits, plan, root, style_idx, apply_style, insert_text, insert_picture, log=print):
    """plan(locate)대로 한/글에서 고친다 → 기록. apply_style(s, idx, 이름)·insert_text(s, 글)·insert_picture(s, 경로, [mm, mm])는
    작성기 함수(같은 호출 — 표 칸 쓰기·칸 그림)."""
    rec = {"cover": None, "revision": None}
    if not plan:
        return rec
    ctrls = body_table_ctrls(s)
    n_tables = len(read(s.s.export_hwpml())["tables"])
    if len(ctrls) != n_tables:
        raise FrontEditError("조판 개체 목록의 본문 표 %d개 ≠ HWPML %d개 — 맞출 수 없어 앞부분을 고치지 않았다"
                             % (len(ctrls), n_tables))
    if "cover" in plan:
        cp = edits["cover_picture"]
        path = Path(root) / cp["file"]
        if not path.is_file():
            raise SpecError("표지 그림 파일이 없다: %s" % cp["file"])
        enter_table(s, ctrls[plan["cover"]])
        goto_cell(s, 0, 0)
        clear_cell(s)
        insert_picture(s, cp["file"], cp["size"])
        s.s.run("ParagraphShapeAlignCenter")
        leave(s)
        rec["cover"] = {"file": cp["file"], "size": cp["size"]}
        log("표지 그림: %s %s mm" % (cp["file"], cp["size"]))
    if "revision" in plan:
        enter_table(s, ctrls[plan["revision"]])
        n, shapes = 0, {}
        for c, r in sorted(plan["ref"].items()):               # 손대기 전에 기준 칸의 직접 서식을 읽어 둔다
            goto_cell(s, r, c)
            shapes[c] = get_shapes(s)
        for (r, c), text in sorted(plan["want"].items()):
            if (r, c) in plan["keep"]:
                continue
            goto_cell(s, r, c)
            clear_cell(s)
            st = plan["col_style"][c]
            if st and text:
                if st not in style_idx:
                    raise SpecError("이력서 칸 스타일이 문서에 없다: %s" % st)
                apply_style(s, style_idx, st)
            if text and c in shapes:
                set_shapes(s, shapes[c])
            for k, line in enumerate(text.split("\n")):
                if k:
                    s.s.run("BreakPara")
                    if c in shapes:
                        set_shapes(s, shapes[c])
                if line:
                    insert_text(s, line)
            n += 1
        leave(s)
        rec["revision"] = {"rows": len(edits["revision"]["rows"]), "cells": n, "col_style": plan["col_style"],
                           "kept": sorted(plan["keep"])}
        log("이력서: 줄 %d · 칸 %d" % (len(edits["revision"]["rows"]), n))
    s._model = None
    return rec
