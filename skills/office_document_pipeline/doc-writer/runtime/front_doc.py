#!/usr/bin/env python3
"""앞부분 도구 (P-132) — 이미 쓴 문서(.hwpx)의 표지 그림·목차·표목차·그림목차를 채워 새 파일로 저장한다.

    python <doc-writer>/runtime/front_doc.py <대상.hwpx> --out <새.hwpx> [--cover <표지 출처.hwpx>] [--no-toc]
                                             [--report <보고.md>] [--timeout 300] [--protection required|preserve]
                                             [--project-root <프로젝트>]

경로(대상·출력·표지 출처·보고)는 작업 프로젝트 기준이다(절대 경로도 된다). office-drm-bridge 의 front 연산이 이 도구를 부른다
(drmHWP P-132 tools/doc-writer/front_doc.py 를 runtime 으로 옮김, 11-24).

대상은 열기만 하고 결과는 늘 새 파일이다(insert_doc 과 같은 규칙). 작성기(write_doc)로 쓴 문서·끼워 넣은 문서·사용자가 손본 문서
모두에 돌린다 — 다시 돌리면 목차를 새로 만든다(새로 고침). 공통 템플릿 앞부분(08_표지_제목 '목 차'·'표 목 차'·'그 림 목 차',
표지 1×1 표)을 가정한다.

목차(기본) — 한/글 '차례 만들기'(MakeContents)를 텍스트로 넣고 후처리한다(사용자 작성 방식, 실측 P-132 front_poc):
  아래 자리부터(그림 → 표 → 제목) 그 자리의 지난 항목(글자 있는 문단)을 지우고, 제목 다음 문단에서 MakeContents
  (Make 제목 17 = 제목 차례 1 + 개요 문단으로 모으기 16 · 표 2 · 그림 4, Type 1 = 텍스트로 넣기, Hyperlink 0, Level 7 = 모든 수준).
  Type 0 은 HAction.Execute 가 한/글 안 예외로 끝난다(실측). 한/글이 넣은 머리 줄('<제목 차례>' 등)·빈 문단과 캡션 글자 없는
  빈 항목('표 N ⇥쪽'·'그림 N ⇥쪽' — 앞부분 표·표지 그림·머리말/꼬리말 선)을 지우고, 항목에 11_표지_목차(두 번 — F-109).
  번호 꼴은 한/글 그대로('1.1.'). 표목차 쪽 = 표 첫 칸의 인쇄 쪽(캡션이 있는 쪽): 한/글은 쪽을 넘는 표를 끝나는 쪽으로, 다음 쪽으로
  밀린 배치 표를 앞 쪽으로 적는다(drmHWP P-181 실측 — 714쪽 문서 표 606 중 66) — 표마다 첫 칸에서 쪽을 읽어 항목을 바로잡는다.
표지(--cover) — 표지 그림은 DRM 보호 그림이라 파일로 꺼낼 수 없고(P-077 images 건너뜀) 클립보드도 막혀 있다(실측) →
  출처를 열어 첫 문단(그릇) + 표지 표 문단만 남긴 보호 꾸러미(<출력>.cover_pack.hwpx, 끝나면 지운다)를 만들고, 대상 표지 표
  문단 뒤 새 문단에 InsertFile(KeepStyle 0) → 끼운 범위에서 그림 든 표 문단만 남김 → 대상의 옛 표지 표 문단을 지운다
  (사용자 선택 (나) '표 통째로 옮기기'). 표 높이는 출처 표를 따른다.
표지 그림 가운데 — 표지 표 칸의 그림 문단이 가운데 정렬이 아니면(옮긴 표·원래 있던 그림 모두) 그 칸으로 들어가
  (HeadCtrl 첫 표 → SetPosBySet → FindCtrl → ShapeObjTableSelCell → Cancel) ParagraphShapeAlignCenter (사용자 P-132 '표 안의 그림에
  가운데 정렬'). 쓴 뒤 그 문단 정렬 Center·다른 앞부분 표 칸 그대로·표지 표 크기·쪽 배치 그대로를 본다.

쓴 뒤 HWPML·한/글로 확인하고 어긋나면 저장하지 않는다(종료코드 1):
  앞부분 = 쓰기 전(목차 항목·표지 표 문단 빼고 글자·스타일·문단 모양, 문단 차례), 표지 표 자리 같음·그림 1개(= 출처 그림 크기)·
  표 가로 같음·표지 다음 문단 쪽 차례 같음, 목차 항목 = 본문 제목(둘째 구역부터 COMSAF 개요 N — 수준·글자·차례, 쪽 = 그 제목의
  인쇄 쪽), 표·그림 목차 = 본문 캡션 글자 차례, 표목차 쪽 = 표 첫 칸 인쇄 쪽, 항목 스타일 11_표지_목차, 머리 줄 없음, 본문 글자·캡션·머리말·꼬리말·새 번호
  조판 수 그대로, 기존 스타일 정의 그대로, 본문 첫 쪽 인쇄 번호 그대로, DocuRay 저장·다시 열기·대상 바뀌지 않음.
경고만: 그림 항목 쪽이 그 개체 문단 인쇄 쪽과 다름, 쪽을 못 읽음(표 첫 칸 쪽을 못 읽은 표는 한/글이 적은 쪽 그대로), 더해진 스타일.

종료코드: 0 성공 / 1 확인 실패·저장 실패 / 2 사전조건 / 3 평문 저장 / 4 열기 실패 / 5 시간초과 / 6 COM 없음
"""
import argparse
import datetime
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _paths import project_root  # noqa: E402
ROOT = project_root(HERE)
import insert_doc as ins        # noqa: E402  (write_doc·hwpx-drm 경로도 잡는다)
import figure_pack as fp        # noqa: E402
import write_doc as wd          # noqa: E402
import front_edit as fe         # noqa: E402  (표 칸 들어가기 — P-132 probe9 와 같은 길)
import hwp_session as hs        # noqa: E402
import hwpx_api as api          # noqa: E402
import hwpml_parse as hp        # noqa: E402
import render_md as rm          # noqa: E402

TITLE_STYLE, ENTRY_STYLE = "08_표지_제목", "11_표지_목차"
# 목차 자리: (제목 글자(빈칸 뺌), MakeContents Make 비트, 한/글이 넣는 머리 줄)
KINDS = (("목차", 17, "<제목 차례>"), ("표목차", 2, "<표 차례>"), ("그림목차", 4, "<그림 차례>"))
CAPTION_KIND = {"표목차": "표", "그림목차": "그림"}
JUNK_RX = re.compile(r"^(표|그림)\s*\d+\s*$")                  # 캡션 글자 없는 표·그림 항목(번호만)
ENTRY_NUM = re.compile(r"^(\d+(?:\.\d+)*)\.?\s+(.*)$", re.S)     # 제목 항목 '1.1. 적용범위'
HEADING_STYLE = re.compile(r"^COMSAF 개요 (\d)$")
MAKE_TYPE, MAKE_LEVEL = 1, 7


class FrontError(api.MapError):
    code = 1


SpecError = ins.SpecError


# ------------------------------------------------------------------ HWPML 읽기 (한/글 없이 시험한다)

def para_text(p):
    """문단에 바로 든 글자(CHAR 글자 + 인라인 TAB 등 — hwpml_parse.INLINE_CHARS). 표 칸 등 안쪽 목록은 뺀다."""
    out = []
    for t in p.findall("TEXT"):
        for e in t:
            if e.tag != "CHAR":
                continue
            out.append(e.text or "")
            for c in e:
                out.append(hp.INLINE_CHARS.get(c.tag, ""))
                out.append(c.tail or "")
    return "".join(out)


def read_doc(x):
    """HWPML → {"front": 첫 구역 최상위 문단 [{i, style, parashape, charshapes, text}], "sections": 구역별 문단 수,
    "styles": 스타일 이름 수, "body": 둘째 구역부터 문단 글자, "heads": 본문 제목 [(수준, 글자, 루트)],
    "captions": 본문 캡션 [(종류, 글자 '그림 N 제목', 루트)]}. 루트 = 구역을 이어 센 MovePos 번호."""
    root = ins.wd_root(x)
    names = {st.get("Id"): st.get("Name") for st in root.iter("STYLE")}
    secs = root.find("BODY").findall("SECTION")
    front = [{"i": i, "style": names.get(p.get("Style")), "parashape": p.get("ParaShape"),
              "charshapes": sorted({t.get("CharShape") for t in p.findall("TEXT")}), "text": para_text(p)}
             for i, p in enumerate(secs[0].findall("P"))]
    body, heads, caps, base = [], [], [], len(front)
    for sec in secs[1:]:
        for j, p in enumerate(sec.findall("P")):
            body.append(para_text(p))
            g = HEADING_STYLE.match(names.get(p.get("Style")) or "")
            if g:
                heads.append((int(g.group(1)), para_text(p), base + j))
            for obj in p.iter():
                if obj.tag not in ("TABLE", "PICTURE"):
                    continue
                cap = obj.find("SHAPEOBJECT/CAPTION")
                if cap is not None:
                    caps.append(("표" if obj.tag == "TABLE" else "그림", caption_text(cap), base + j))
        base += len(sec.findall("P"))
    return {"front": front, "sections": [len(s.findall("P")) for s in secs], "styles": len(names), "body": body,
            "heads": heads, "captions": caps}


def caption_text(cap):
    """캡션 글자 — 자동 번호(AUTONUM Number)를 글자로 넣어 '그림 3 제목' 꼴(한/글 차례 항목과 같은 꼴)."""
    out = []
    for t in cap.iter("TEXT"):
        for e in t:
            if e.tag == "CHAR":
                out.append(e.text or "")
                for c in e:
                    out.append(hp.INLINE_CHARS.get(c.tag, ""))
                    out.append(c.tail or "")
            elif e.tag == "AUTONUM":
                out.append(e.get("Number", ""))
    return re.sub(r"\s+", " ", "".join(out)).strip()


def toc_regions(front):
    """목차 제목 세 자리 → {키: (제목 루트, 영역 끝 루트)} — 영역 = 제목 다음 ~ 다음 목차 제목 앞(마지막은 첫 구역 끝).
    셋이 다 있고 차례가 목차 → 표목차 → 그림목차여야 한다(공통 템플릿)."""
    keys = [k for k, _, _ in KINDS]
    heads = [(wd._norm(p["text"]), p["i"]) for p in front if p["style"] == TITLE_STYLE and wd._norm(p["text"]) in keys]
    got = [k for k, _ in heads]
    if got != keys:
        raise SpecError("앞부분 목차 제목(%s, %s)이 %s 차례로 하나씩 있어야 한다 — 지금 %s" % (TITLE_STYLE, "·".join(keys),
                                                                                    keys, got))
    return {k: (i, (heads[n + 1][1] - 1) if n + 1 < len(heads) else len(front) - 1) for n, (k, i) in enumerate(heads)}


def entries(front, region):
    """영역 안 항목(글자 있는 문단) → [(루트, 글자(탭 앞), 쪽 글자|None)]."""
    i0, i1 = region
    out = []
    for p in front[i0 + 1:i1 + 1]:
        t = p["text"]
        if not t.strip():
            continue
        head, tab, page = t.rpartition("\t")
        out.append((p["i"], head if tab else t, page.strip() if tab else None))
    return out


def is_junk(text):
    return bool(JUNK_RX.match((text or "").strip()))


def cover_table(x):
    """첫 구역에서 표가 든 첫 최상위 문단 → (루트, {cells, table_mm, pictures_mm}) — 공통 템플릿 표지 그림 칸(s0.t0). 없으면 (None, None)."""
    root = ins.wd_root(x)
    for i, p in enumerate(root.find("BODY").findall("SECTION")[0].findall("P")):
        tb = next(p.iter("TABLE"), None)
        if tb is None:
            continue
        return i, {"cells": sum(1 for _ in tb.iter("CELL")), "table_mm": _size(tb),
                   "pictures_mm": [_size(pic) for pic in tb.iter("PICTURE")]}
    return None, None


def cover_cell_align(x):
    """표지 표(첫 구역 첫 표) 칸 문단마다 (문단 모양 번호, 정렬) — 그림이 든 문단만. 정렬은 머리 PARASHAPE Align."""
    root = ins.wd_root(x)
    align = {ps.get("Id"): ps.get("Align") for ps in root.iter("PARASHAPE")}
    r, _ = cover_table(x)
    if r is None:
        return []
    p = root.find("BODY").findall("SECTION")[0].findall("P")[r]
    tb = next(p.iter("TABLE"))
    return [(cp.get("ParaShape"), align.get(cp.get("ParaShape"))) for cell in tb.iter("CELL") for cp in cell.iter("P")
            if next(cp.iter("PICTURE"), None) is not None]


def front_cells(x, skip):
    """첫 구역 표 칸 문단(문단 모양·스타일·글자) — skip 루트(표지 표) 밖. 앞부분 대조에 칸 안을 더한다."""
    root = ins.wd_root(x)
    out = []
    for i, p in enumerate(root.find("BODY").findall("SECTION")[0].findall("P")):
        if i in skip:
            continue
        for tb in p.iter("TABLE"):
            out += [(i, cp.get("ParaShape"), cp.get("Style"), para_text(cp)) for cell in tb.iter("CELL") for cp in cell.iter("P")]
    return out


def _size(el):
    sz = el.find("SHAPEOBJECT/SIZE")
    if sz is None or not (sz.get("Width") or "").isdigit():
        return None
    return [round(int(sz.get("Width")) / ins.MM, 1), round(int(sz.get("Height")) / ins.MM, 1)]


def front_keep(front, drop):
    """앞부분 대조 꼴 — drop 루트를 뺀 (글자, 스타일, 문단 모양) 차례."""
    return [(p["text"], p["style"], p["parashape"]) for p in front if p["i"] not in drop]


def toc_drop(front, regions):
    """목차 영역 안 글자 있는 문단(항목) 루트."""
    return {i for r in regions.values() for i, _, _ in entries(front, r)}


def layout(front, region):
    """목차 영역 배치 → (제목과 첫 항목 사이 문단 수, 항목이 한 덩어리인가). 항목이 없으면 (None, True)."""
    ent = [i for i, _, _ in entries(front, region)]
    if not ent:
        return None, True
    return ent[0] - region[0] - 1, ent == list(range(ent[0], ent[-1] + 1))


def want_lead(front, region):
    """만든 뒤 제목과 첫 항목 사이 문단 수 — 지난 항목이 있었으면 그 배치, 없으면 제목 다음이 빈 문단일 때 1(사용자 판:
    제목 · 빈 줄 · 항목) 아니면 0. build_toc 의 캐럿 자리와 같은 규칙."""
    lead, _ = layout(front, region)
    if lead is not None:
        return lead
    t, end = region
    return 1 if end > t and not front[t + 1]["text"].strip() else 0


def check_heading_entries(heads, got):
    """제목 항목 [(루트, 글자, 쪽)] 을 본문 제목 [(수준, 글자, 루트)] 과 견준다 → 다른 곳 [(차례, 항목, 수준, 제목)]."""
    bad = []
    for n in range(max(len(heads), len(got))):
        if n >= len(heads) or n >= len(got):
            bad.append((n, got[n][1] if n < len(got) else None, heads[n][0] if n < len(heads) else None,
                        heads[n][1] if n < len(heads) else None))
            continue
        lv, text, _ = heads[n]
        g = ENTRY_NUM.match(got[n][1])
        if not g or wd._norm(g.group(2)) != wd._norm(text) or len(g.group(1).split(".")) != lv:
            bad.append((n, got[n][1], lv, text))
    return bad


def check_caption_entries(caps, kind, got):
    want = [t for k, t, _ in caps if k == kind]
    have = [t for _, t, _ in got]
    return [(n, w, h) for n, (w, h) in enumerate(zip(want, have)) if wd._norm(w) != wd._norm(h)] + (
        [("수", len(want), len(have))] if len(want) != len(have) else [])


# ------------------------------------------------------------------ 한/글 단계

def delete_roots(s, idxs, n_front):
    """첫 구역 루트들(오름차순)을 이어진 묶음으로 뒤에서부터 지운다 → 쓴 길 목록. 묶음 [a, b] 는 a 처음 → b+1 처음을 골라
    지운다(실측 P-132 V2: 앞 문단·b+1 문단 그릇 그대로). 앞 문단 끝부터 고르면(figure_pack.tail_delete) 앞 문단이 빈 문단일 때
    한/글이 그 문단에 지운 문단의 모양을 입힌다(실측 V1: 목차 제목 다음 빈 문단 08_표지_제목 → 11_표지_목차). b 가 첫 구역 끝
    문단이면 다음 구역으로 넘어가지 않게 앞 문단 끝부터 지운다(앞부분 대조가 바뀐 모양을 잡는다)."""
    runs, ways = [], []
    for i in sorted(set(idxs)):
        if runs and runs[-1][1] == i - 1:
            runs[-1][1] = i
        else:
            runs.append([i, i])
    for a, b in reversed(runs):
        if a < 1:
            raise FrontError("첫 문단은 지우지 않는다(구역 정의)")
        if b + 1 < n_front:
            ins.move(s, a)
            for _ in range(b - a + 1):
                s.s.run("MoveSelNextParaBegin")
            s.s.run("Delete")
            ways.append("begin")
        else:
            fp.tail_delete(s, a - 1, b)
            ways.append("tail")
    s._model = None
    return ways


def make_contents(s, make):
    """캐럿 자리에 한/글 차례 만들기(텍스트로 넣기). → Execute 반환."""
    h = s.hwp

    def _do():
        ps = h.HParameterSet.HMakeContents
        h.HAction.GetDefault("MakeContents", ps.HSet)
        ps.Make, ps.Type, ps.Level, ps.Hyperlink, ps.Position = make, MAKE_TYPE, MAKE_LEVEL, 0, 0
        return bool(h.HAction.Execute("MakeContents", ps.HSet))
    try:
        return s.s.call("MakeContents", _do)
    except hs.TimeoutKilled:
        raise
    except Exception as e:                                      # pywin32 com_error — 실측: Type 0 이면 RPC_E_SERVERFAULT
        raise FrontError("차례 만들기(MakeContents Make %d Type %d) 실패: %s" % (make, MAKE_TYPE, e))


def style_range(s, idx, a, b, name):
    """루트 a~b 문단을 골라 스타일을 두 번(F-109 — 직접 모양 지우기, '덮어 쓸까요?' 자동 예)."""
    ins.move(s, a)
    for _ in range(b - a):
        s.s.run("MoveSelNextParaBegin")
    s.s.run("MoveSelParaEnd")
    wd.apply_style_clean(s, idx, name, False, True)
    s.s.run("Cancel")


def build_toc(s, idx, key, make, head_line):
    """한 목차 자리: 지난 항목 지우기 → 차례 만들기 → 머리 줄·넣은 빈 문단·빈 항목 지우기 → 항목 스타일. → 기록."""
    r = {}
    d = read_doc(s.s.export_hwpml())
    region = toc_regions(d["front"])[key]
    old = [i for i, _, _ in entries(d["front"], region)]
    # 캐럿 앞 문단: 지난 항목이 있으면 그 바로 앞(배치 그대로 — 지우기 V2 는 그 문단을 건드리지 않는다), 없으면 제목 다음이
    # 빈 문단일 때 그 문단(사용자 판 배치: 제목 · 빈 줄 · 항목), 아니면 제목
    anchor = region[0] + want_lead(d["front"], region)
    r["deleted"] = len(old)
    if old:
        delete_roots(s, old, len(d["front"]))
    d = read_doc(s.s.export_hwpml())
    t, end = toc_regions(d["front"])[key]
    # 캐럿 앞 문단 끝에 새 문단(캐럿)을 만들어 거기서 차례를 만들고 나중에 함께 지운다 — 템플릿 빈 문단에서 만들면 한/글이 그
    # 문단의 문단 모양을 바꾼다(실측 front_doc 첫 실행: 3 → 25)
    if t != region[0]:
        raise FrontError("%s: 지난 항목을 지운 뒤 목차 제목 자리가 바뀌었다(%d → %d)" % (key, region[0], t))
    ins.move(s, anchor)
    ins.end_of_para(s)
    s.s.run("BreakPara")
    caret, n0 = anchor + 1, len(d["front"]) + 1
    r["make_ok"] = make_contents(s, make)
    d = read_doc(s.s.export_hwpml())
    added = len(d["front"]) - n0
    seg = d["front"][caret + 1:caret + 1 + added]               # 한/글이 넣은 문단(캐럿 문단 뒤)
    heads = [p["i"] for p in seg if p["text"].strip() == head_line]
    items = [p for p in seg if p["i"] not in heads and p["text"].strip()]
    odd = [p["text"] for p in items if "\t" not in p["text"]]
    if odd:
        raise FrontError("%s: 차례 항목 꼴('글자⇥쪽')이 아닌 문단 %s" % (key, odd[:3]))
    empties = [p["i"] for p in seg if not p["text"].strip()]
    junk = [p["i"] for p in items if is_junk(p["text"].rpartition("\t")[0])]
    r.update({"added": added, "head_lines": len(heads), "empties": len(empties),
              "junk": [d["front"][i]["text"] for i in junk]})
    if len(heads) != 1:
        raise FrontError("%s: 한/글 머리 줄 %r 이 %d개(실측 1) — 차례 만들기 결과 꼴이 다르다" % (key, head_line, len(heads)))
    r["delete_ways"] = delete_roots(s, [caret] + heads + junk + empties, len(d["front"]))
    d = read_doc(s.s.export_hwpml())
    t, end = toc_regions(d["front"])[key]
    ent = entries(d["front"], (t, end))
    if ent:
        style_range(s, idx, ent[0][0], ent[-1][0], ENTRY_STYLE)
    r["entries"] = len(ent)
    return r


def caption_tables(x):
    """본문 최상위 표 차례(HeadCtrl 본문 표와 같은 차례 — front_edit.read 와 같은 셈) 가운데 캡션 달린 것 → ([(차례, 캡션 글자)], 표 수)."""
    out, k = [], 0
    for sec in ins.wd_root(x).find("BODY").findall("SECTION"):
        for p in sec.findall("P"):
            for t in p.findall("TEXT"):
                for e in t:
                    if e.tag == "TABLE":
                        cap = e.find("SHAPEOBJECT/CAPTION")
                        if cap is not None:
                            out.append((k, caption_text(cap)))
                        k += 1
    return out, k


def table_start_pages(s, x, caps):
    """캡션 달린 표마다 첫 칸의 인쇄 쪽 → ([쪽 | None], 오류 글 | None). 캡션 차례가 caps(read_doc 표 캡션)·조판 개체 목록의 본문 표 수가
    HWPML 과 다르면(글상자·칸 안 표 등) 맞출 수 없어 오류 글만."""
    tabs, n = caption_tables(x)
    if [t for _, t in tabs] != [cp[1] for cp in caps]:
        return None, "캡션 달린 최상위 표 %d개가 본문 표 캡션 %d개와 다르다" % (len(tabs), len(caps))
    ctrls = fe.body_table_ctrls(s)
    if len(ctrls) != n:
        return None, "조판 개체 목록의 본문 표 %d개 ≠ HWPML %d개" % (len(ctrls), n)
    out = []
    for k, _ in tabs:
        try:
            fe.enter_table(s, ctrls[k])
            out.append(wd.one_page(wd.page_reads(s)))
        except hs.TimeoutKilled:
            raise
        except Exception:                                      # 칸에 못 들어간 표 — 그 표만 못 읽은 것으로
            out.append(None)
    ins.move(s, 0)                                             # 본문 목록으로 나온다
    return out, None


def fix_entry_pages(s, front, region, pages):
    """목차 항목(글자⇥쪽)의 쪽 글자를 pages 로 — 다른 항목만: 문단 끝에서 지난 쪽 글자를 골라 지우고 새 쪽을 넣는다(글자 모양은 앞
    글자를 잇는다). → 고친 [(차례, 전, 후)]. 항목 글자가 '…⇥쪽' 으로 끝나지 않으면 FrontError."""
    texts = {p["i"]: p["text"] for p in front}
    fixed = []
    for n, ((i, _, page), want) in enumerate(zip(entries(front, region), pages)):
        if want is None or page == str(want):
            continue
        if not page or not page.isdigit() or not texts[i].endswith("\t" + page):
            raise FrontError("표목차 항목 꼴이 '글자⇥쪽' 이 아니다: %r" % texts[i][-40:])
        ins.move(s, i)
        ins.end_of_para(s)
        for _ in page:
            s.s.run("MoveSelLeft")
        s.s.run("Delete")
        wd.insert_text(s, str(want))
        fixed.append((n, page, str(want)))
    return fixed


def make_cover_pack(s, src, pack, protection="required"):
    """출처를 열어 첫 문단 + 표지 표 문단만 남겨 pack 에 보호 저장 → 기록. 표지 표는 1×1 · 그림 1개여야 한다."""
    s.open(src)
    r, info = cover_table(s.s.export_hwpml())
    if r is None or info["cells"] != 1 or len(info["pictures_mm"]) != 1:
        raise SpecError("표지 출처의 첫 표가 그림 하나 든 1×1 표가 아니다: %s" % info)
    if r == 0:
        raise SpecError("표지 출처의 표가 첫 문단에 있다 — 첫 문단을 그릇으로 남기는 길만 실측했다")
    fp.keep_roots(s, [r])
    r2, info2 = cover_table(s.s.export_hwpml())
    if r2 != 1 or info2 != info:
        raise FrontError("표지 꾸러미가 첫 문단 + 표 문단 꼴이 아니다(표 루트 %s, %s)" % (r2, info2))
    if pack.exists():
        pack.unlink()
    try:
        sv = s.save(out=pack, protection=protection)
    except api.PlaintextSaved as e:
        e.rec["pack"] = True
        raise
    return {"source_table": dict(info, root=r), "save": {k: sv.get(k) for k in ("head", "protected", "reopen")}}


def move_cover(s, pack):
    """대상 표지 표 문단 뒤 새 문단에 꾸러미를 끼우고 그림 든 표 문단만 남긴 뒤 옛 표지 표 문단을 지운다 → 기록."""
    x0 = s.s.export_hwpml()
    rt, info0 = cover_table(x0)
    if rt is None or info0["cells"] != 1:
        raise SpecError("대상 앞부분에 1×1 표지 표가 없다: %s" % info0)
    n0 = len(read_doc(x0)["front"])
    ins.move(s, rt)
    ins.end_of_para(s)
    s.s.run("BreakPara")
    ok = ins.insert_file(s, pack)
    x1 = s.s.export_hwpml()
    n1 = len(read_doc(x1)["front"])
    first, last = rt + 1, rt + 1 + (n1 - (n0 + 1))
    sec0 = ins.wd_root(x1).find("BODY").findall("SECTION")[0].findall("P")
    keep = [i for i in range(first, min(last, len(sec0) - 1) + 1)
            if any(True for tb in sec0[i].iter("TABLE") for _ in tb.iter("PICTURE"))]
    rec = {"before": dict(info0, root=rt), "insert_ok": ok, "inserted_range": [first, last], "with_picture": keep}
    if not ok or len(keep) != 1:
        raise FrontError("표지 꾸러미 끼우기 실패(반환 %s, 그림 든 표 문단 %s)" % (ok, keep))
    k = keep[0]
    if k < last:
        fp.tail_delete(s, k, last)
    if k > first:
        fp.tail_delete(s, first - 1, k - 1)
    fp.tail_delete(s, rt - 1, rt)                                # 옛 표지 표 문단
    s._model = None
    rt2, info2 = cover_table(s.s.export_hwpml())
    rec["after"] = dict(info2 or {}, root=rt2)
    return rec


def center_cover(s, rt):
    """표지 표 칸으로 들어가(HeadCtrl 첫 표 → SetPosBySet(GetAnchorPos) → FindCtrl → ShapeObjTableSelCell → Cancel — 실측 P-132
    probe9: 캐럿 목록 0 이 아닌 칸 목록) 칸 문단 가운데 정렬(ParagraphShapeAlignCenter — 글자처럼 취급한 그림은 문단 정렬을
    따른다, 작성기 표 가운데와 같은 동작). 확인은 쓴 뒤 HWPML(표지 칸 그림 문단 정렬 Center·다른 앞부분 칸 그대로)."""
    h = s.hwp
    c = s.s.call("HeadCtrl", lambda: h.HeadCtrl)
    while c is not None and c.CtrlID != "tbl":
        c = c.Next
    if c is None:
        raise FrontError("표지 표 조판 개체를 찾지 못했다(HeadCtrl)")
    s.s.call("SetPosBySet", h.SetPosBySet, c.GetAnchorPos(0))
    s.s.call("FindCtrl", h.FindCtrl)
    s.s.run("ShapeObjTableSelCell")
    s.s.run("Cancel")
    pos = wd.get_pos(s)
    if pos is None or pos[0] == 0:
        raise FrontError("표지 표 칸으로 들어가지 못했다(GetPos %s)" % (pos,))
    s.s.run("ParagraphShapeAlignCenter")
    ins.move(s, rt)                                             # 본문 목록으로 나온다
    s._model = None
    return {"cell_pos": list(pos)}


def page_order(s, r):
    """루트 r 처음의 쪽 차례(1부터 — 인쇄 번호 아님). 못 읽으면 None."""
    try:
        s.s.call("MovePos", s.hwp.MovePos, 0, r, 0)
        return int(s.s.call("CurrentPage", lambda: s.hwp.XHwpDocuments.Active_XHwpDocument.XHwpDocumentInfo.CurrentPage)) + 1
    except hs.TimeoutKilled:
        raise
    except Exception:
        return None


def front(s, target, out, cover=None, toc=True, pack=None, log=print, protection="required"):
    """대상을 열어 표지·목차를 채우고 확인해 저장 → 기록 dict (rec["ok"])."""
    rec = {"target": str(target), "out": str(out), "cover_source": str(cover) if cover else None, "toc": toc,
           "ok": False, "warnings": []}
    if cover:
        pack = pack or Path(out).with_name(Path(out).stem + ".cover_pack.hwpx")
        rec["pack"] = make_cover_pack(s, cover, pack, protection=protection)
    s.open(target)
    x0 = s.s.export_hwpml()
    d0 = read_doc(x0)
    m0 = s.model(refresh=True)
    idx = wd.style_index(m0)
    for name in (ENTRY_STYLE, TITLE_STYLE):
        if name not in idx:
            raise SpecError("대상 문서에 스타일이 없다: %s" % name)
    regions0 = toc_regions(d0["front"]) if toc else {}
    rt0, cov0 = cover_table(x0)
    if cover and (rt0 is None or cov0["cells"] != 1):
        raise SpecError("대상 앞부분에 1×1 표지 표가 없다: %s" % cov0)
    cells0 = front_cells(x0, {rt0})
    caps0 = ins.captions(m0)
    hf0 = {k: [h.get("text") for h in m0[k]] for k in ("headers", "footers")}
    newnum0 = ins.count_newnum(x0)
    page0 = wd.print_page(s, d0["sections"][0]) if len(d0["sections"]) > 1 else None
    probe = [i for i in (rt0 + 1, rt0 + 3) if rt0 is not None and i < len(d0["front"])]
    pages_before = [page_order(s, i) for i in probe]
    rec["before"] = {"sections": d0["sections"], "styles": d0["styles"], "cover": cov0,
                     "entries": {k: len(entries(d0["front"], r)) for k, r in regions0.items()}}
    old = wd.msgbox_mode(s, wd.MSGBOX_YES)                      # 같은 스타일 다시 입힘 '덮어 쓸까요?' → 예 (D-039)
    try:
        if cover:
            rec["cover"] = move_cover(s, pack)
        xa = s.s.export_hwpml()                                 # 표지 그림 가운데 — 그림 든 칸 문단이 가운데가 아니면
        al = cover_cell_align(xa)
        if al and any(a != "Center" for _, a in al):
            rec["center"] = dict(center_cover(s, cover_table(xa)[0]), before=al)
        steps = {}
        for key, make, head in (reversed(KINDS) if toc else ()):
            log("목차 %s" % key)
            steps[key] = build_toc(s, idx, key, make, head)
        rec["steps"] = steps
        starts = None
        if toc:                                                 # 표목차 쪽 = 표 시작 쪽(첫 칸) — 한/글은 끝나는 쪽을 적는다(P-181)
            xb = s.s.export_hwpml()
            db = read_doc(xb)
            tcaps = [cp for cp in db["captions"] if cp[0] == "표"]
            starts, err = table_start_pages(s, xb, tcaps)
            tp = {"tables": len(tcaps), "unread": None if starts is None else starts.count(None), "fixed": 0, "error": err}
            rec["table_pages"] = tp
            if starts is not None:
                fixed = fix_entry_pages(s, db["front"], toc_regions(db["front"])["표목차"], starts)
                tp.update(fixed=len(fixed), sample=fixed[:10])
                log("표목차 쪽: 표 %d · 바로잡음 %d · 못 읽음 %d" % (len(tcaps), len(fixed), tp["unread"]))
            if err or tp["unread"]:
                rec["warnings"].append("표목차 쪽 — 표 시작 쪽을 읽지 못한 곳(한/글이 적은 쪽 그대로, 쪽을 넘는 표는 화면 확인): %s"
                                       % (err or "%d곳" % tp["unread"]))
    finally:
        if old is not None:
            wd.msgbox_mode(s, old)
    x1 = s.s.export_hwpml()
    d1 = read_doc(x1)
    m1 = s.model(refresh=True)
    problems = []
    # 앞부분 — 목차 항목·표지 표 문단을 빼면 같다
    regions1 = toc_regions(d1["front"]) if toc else {}
    rt1, cov1 = cover_table(x1)
    centered = "center" in rec
    drop0 = toc_drop(d0["front"], regions0) | ({rt0} if cover or centered else set())
    drop1 = toc_drop(d1["front"], regions1) | ({rt1} if cover or centered else set())
    if front_cells(x1, {rt1}) != cells0:
        problems.append("앞부분 표(표지 표 밖) 칸 문단이 바뀌었다")
    al1 = cover_cell_align(x1)
    rec["cover_align"] = al1
    if al1 and any(a != "Center" for _, a in al1):
        problems.append("표지 그림 칸 문단이 가운데 정렬이 아니다 %s" % al1)
    if centered and not cover and (rt1 != rt0 or (cov1 or {}).get("pictures_mm") != cov0["pictures_mm"]
                                   or (cov1 or {}).get("table_mm") != cov0["table_mm"]):
        problems.append("가운데 정렬 뒤 표지 표가 바뀌었다 %s → %s" % (cov0, cov1))
    if centered and not cover:                                  # 표지 다음 문단 쪽 차례 그대로
        rec["center"]["pages"] = [pages_before, [page_order(s, i) for i in probe]]
        if rec["center"]["pages"][0] != rec["center"]["pages"][1]:
            problems.append("가운데 정렬 뒤 표지 쪽 배치가 바뀌었다 %s" % rec["center"]["pages"])
    if front_keep(d0["front"], drop0) != front_keep(d1["front"], drop1):
        a, b = front_keep(d0["front"], drop0), front_keep(d1["front"], drop1)
        at = next((n for n, (u, v) in enumerate(zip(a, b)) if u != v), min(len(a), len(b)))
        problems.append("앞부분(목차 항목·표지 표 밖)이 바뀌었다 — 문단 %d → %d, 첫 다른 곳 %d: %r → %r" % (
            len(a), len(b), at, a[at] if at < len(a) else None, b[at] if at < len(b) else None))
    if cover:
        src_pic = rec["pack"]["source_table"]["pictures_mm"]
        pages_after = [page_order(s, i) for i in probe]
        rec["cover"].update({"pages": [pages_before, pages_after],
                             "table_height_mm": [cov0["table_mm"][1] if cov0["table_mm"] else None,
                                                 cov1["table_mm"][1] if cov1 and cov1["table_mm"] else None]})
        if rt1 != rt0 or not cov1 or cov1["pictures_mm"] != src_pic or cov1["cells"] != 1:
            problems.append("표지 표가 기대와 다르다(자리 %s → %s, %s, 출처 그림 %s)" % (rt0, rt1, cov1, src_pic))
        elif (cov0["table_mm"] or [None])[0] != (cov1["table_mm"] or [None])[0]:
            problems.append("표지 표 가로가 바뀌었다 %s → %s" % (cov0["table_mm"], cov1["table_mm"]))
        if pages_before != pages_after or None in pages_before:
            problems.append("표지 다음 문단 쪽 차례가 다르거나 못 읽었다 %s → %s" % (pages_before, pages_after))
    # 목차 항목 = 본문
    checks = {}
    for key, _, head in (KINDS if toc else ()):
        got = entries(d1["front"], regions1[key])
        styles = sorted({d1["front"][i]["style"] for i, _, _ in got})
        lead, joined = layout(d1["front"], regions1[key])
        c = {"want": None, "got": len(got), "styles": styles, "lead": [want_lead(d0["front"], regions0[key]), lead]}
        if got and (lead != c["lead"][0] or not joined):
            problems.append("%s: 항목 배치가 다르다(제목과 첫 항목 사이 문단 %s, 기대 %s, 한 덩어리 %s)" % (key, lead, c["lead"][0], joined))
        if any(t.strip() == head for _, t, _ in got) or any(is_junk(t) for _, t, _ in got):
            problems.append("%s: 머리 줄·빈 항목이 남았다" % key)
        if got and styles != [ENTRY_STYLE]:
            problems.append("%s: 항목 스타일이 %s 가 아니다 %s" % (key, ENTRY_STYLE, styles))
        if key == "목차":
            c["want"] = len(d1["heads"])
            bad = check_heading_entries(d1["heads"], got)
            pages = [(n, e[2], wd.print_page(s, h[2])) for n, (h, e) in enumerate(zip(d1["heads"], got))]
            pbad = [p for p in pages if p[2] is not None and str(p[2]) != str(p[1])]
            unread = [p for p in pages if p[2] is None]
            c.update({"diff": bad[:5], "page_diff": pbad[:5], "page_unread": len(unread)})
            if bad:
                problems.append("목차 항목이 본문 제목과 다르다 %d곳: %r" % (len(bad), bad[:3]))
            if pbad:
                problems.append("목차 쪽이 본문 제목 인쇄 쪽과 다르다 %d곳: %r" % (len(pbad), pbad[:3]))
            if unread:
                rec["warnings"].append("목차 쪽 대조 — 제목 인쇄 쪽을 못 읽은 곳 %d" % len(unread))
        else:
            kind = CAPTION_KIND[key]
            caps = [cp for cp in d1["captions"] if cp[0] == kind]
            c["want"] = len(caps)
            bad = check_caption_entries(d1["captions"], kind, got)
            c["diff"] = bad[:5]
            if bad:
                problems.append("%s 항목이 본문 캡션과 다르다 %d곳: %r" % (key, len(bad), bad[:3]))
            if key == "표목차" and starts is not None:           # 표 첫 칸 쪽과 견준다 — 개체 문단 쪽은 한/글이 적은 쪽과 같은 자리라
                off = [(n, e[2], w) for n, (w, e) in enumerate(zip(starts, got))   # 어긋남을 잡지 못한다(P-181)
                       if w is not None and str(w) != str(e[2])]
                c["page_diff"] = off[:5]
                if off:
                    problems.append("표목차 쪽이 표 시작 쪽과 다르다 %d곳: %r" % (len(off), off[:3]))
                checks[key] = c
                continue
            pp = [(n, e[2], wd.print_page(s, cp[2])) for n, (cp, e) in enumerate(zip(caps, got))]
            off = [p for p in pp if p[2] is not None and str(p[2]) != str(p[1])]
            c["page_diff"] = off[:5]
            if off:
                rec["warnings"].append("%s 쪽이 개체 문단 인쇄 쪽과 다른 곳 %d(표·그림이 쪽을 넘는 등 — 화면 확인): %r"
                                       % (key, len(off), off[:3]))
        checks[key] = c
    rec["checks"] = checks
    # 본문·문서 전체
    if d1["body"] != d0["body"]:
        problems.append("본문 글자가 바뀌었다")
    if ins.captions(m1) != caps0:
        problems.append("캡션이 바뀌었다")
    for k in ("headers", "footers"):
        if [h.get("text") for h in m1[k]] != hf0[k]:
            problems.append("%s 가 바뀌었다" % ("머리말" if k == "headers" else "꼬리말"))
    if ins.count_newnum(x1) != newnum0:
        problems.append("새 번호 조판 수 %d → %d" % (newnum0, ins.count_newnum(x1)))
    sc = wd.styles_changed(m0, m1)
    rec["styles_changed"] = sc
    if [n for n in sc if not n.startswith("+")]:
        problems.append("기존 스타일 정의가 바뀌었다: %s" % [n for n in sc if not n.startswith("+")])
    if [n for n in sc if n.startswith("+")]:
        rec["warnings"].append("스타일이 더해졌다: %s" % [n[1:] for n in sc if n.startswith("+")])
    page1 = wd.print_page(s, d1["sections"][0]) if len(d1["sections"]) > 1 else None
    rec["body_first_page"] = [page0, page1]
    if page0 != page1:
        problems.append("본문 첫 쪽 인쇄 번호가 바뀌었다 %s → %s" % (page0, page1))
    rec["after"] = {"sections": d1["sections"], "styles": d1["styles"], "cover": cov1,
                    "entries": {k: len(entries(d1["front"], r)) for k, r in regions1.items()}}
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
            Path(out).replace(bad)                              # 확인 안 된 파일을 요청한 이름에 남기지 않는다
            rec["save"]["moved_to"] = str(bad)
        except OSError as e:
            rec["save"]["move_error"] = str(e)
        rec["error"] = "저장 확인 실패 %s" % rec["save"]
        return rec
    rec["ok"] = True
    return rec


# ------------------------------------------------------------------ 보고·명령줄

def write_report(rec, path, started):
    md = ["# 앞부분(표지·목차) 보고", "",
          "> 평문 — 목차 항목(제목·캡션 글자)이 들어 있다. 대상과 같은 보안 등급으로 다룬다.", "",
          "- 실행: %s · `tools/doc-writer/front_doc.py`" % started.isoformat(timespec="seconds"),
          "- 대상 `%s` → 출력 `%s` · 표지 출처 `%s` · 목차 %s · 결과 **%s**" % (
              rec.get("target"), rec.get("out"), rec.get("cover_source"), "만듦" if rec.get("toc") else "안 함",
              "OK" if rec.get("ok") else "FAIL: " + rm.esc(rec.get("error", ""))), ""]
    for key, c in (rec.get("checks") or {}).items():
        md.append("- %s: 본문 %s · 항목 %s · 다름 %s · 쪽 다름 %s" % (key, c.get("want"), c.get("got"), len(c.get("diff") or []),
                                                          len(c.get("page_diff") or [])))
    if rec.get("cover"):
        cv = rec["cover"]
        md.append("- 표지: 자리 %s → %s · 그림 %s · 표 높이 %s · 표지 다음 쪽 차례 %s" % (
            (cv.get("before") or {}).get("root"), (cv.get("after") or {}).get("root"),
            (cv.get("after") or {}).get("pictures_mm"), cv.get("table_height_mm"), cv.get("pages")))
    md.append("")
    if rec.get("warnings"):
        md += ["## 경고", ""] + ["- %s" % rm.esc(w) for w in rec["warnings"]] + [""]
    md += ["## 자세히 (JSON)", "", "```json", json.dumps(rec, ensure_ascii=False, indent=1, default=str), "```", ""]
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(md), encoding="utf-8")
    return path


def build_parser():
    ap = argparse.ArgumentParser(description="이미 쓴 문서의 표지 그림·목차·표목차·그림목차 채우기 → 새 파일(.hwpx)")
    ap.add_argument("target")
    ap.add_argument("--out", required=True)
    ap.add_argument("--cover", help="표지 그림 출처(.hwpx) — 앞부분 첫 표(1×1, 그림 하나)를 통째로 옮긴다")
    ap.add_argument("--no-toc", action="store_true", help="목차 3종을 만들지 않는다(표지만)")
    ap.add_argument("--report")
    ap.add_argument("--timeout", type=int, default=300)
    ap.add_argument("--protection", choices=("preserve", "required"), default="required",
                    help="required(기본)는 보호 저장 필수, preserve 는 평문 대상의 평문 결과를 허용한다(보호 대상·표지 출처면 보호)")
    ap.add_argument("--project-root", help="작업 프로젝트(기본: AI_PROJECT_ROOT 또는 실행 프로젝트)")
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
    started = datetime.datetime.now()
    target, out = (ROOT / args.target).resolve(), (ROOT / args.out).resolve()
    cover = (ROOT / args.cover).resolve() if args.cover else None
    report = ROOT / args.report if args.report else out.with_name(out.stem + ".front_report.md")
    rec = {"target": str(target), "out": str(out), "cover_source": str(cover) if cover else None, "toc": not args.no_toc,
           "ok": False, "error": "실행 중 — 이 보고가 남았으면 끝나지 않았다(콘솔의 오류를 본다)"}
    write_report(rec, report, started)
    code = 2
    pack = out.with_name(out.stem + ".cover_pack.hwpx")
    pack_was_there = pack.exists()                              # 이 실행이 만든 꾸러미만 지운다
    try:
        if not target.is_file():
            raise SpecError("대상이 없다: %s" % target)
        if cover is not None and (not cover.is_file() or cover.suffix.lower() != ".hwpx"):
            raise SpecError("표지 출처는 있는 .hwpx 여야 한다: %s" % cover)
        if args.no_toc and cover is None:
            raise SpecError("할 일이 없다 — --no-toc 이면 --cover 가 있어야 한다")
        if out.suffix.lower() != ".hwpx" or out in (target, cover):
            raise SpecError("출력은 대상·표지 출처와 다른 .hwpx 여야 한다: %s" % out)
        if out.exists():
            raise SpecError("출력 파일이 이미 있다 — 덮어쓰지 않는다: %s" % out)
        if cover is not None and pack_was_there:
            raise SpecError("표지 꾸러미 자리에 파일이 있다 — 지우거나 다른 출력 이름을 쓴다: %s" % pack)
        rec.pop("error")
        with api.HwpxSession(timeout=args.timeout, log=print) as s:
            rec = front(s, target, out, cover=cover, toc=not args.no_toc, pack=pack, log=print, protection=args.protection)
            code = 0 if rec["ok"] else rec.get("code", 1)
    except hs.HwpError as e:
        rec["error"] = "%s: %s" % (type(e).__name__, e)
        code = e.code
    finally:
        if cover is not None and not pack_was_there and pack.exists():
            try:
                pack.unlink()                                   # 꾸러미는 보호 문서지만 남기지 않는다
            except OSError as e:
                rec.setdefault("warnings", []).append("표지 꾸러미를 지우지 못했다 %s: %s" % (pack, e))
    print("%s — %s" % ("OK" if rec.get("ok") else "FAIL", rec.get("error", rec.get("out"))))
    print("보고: %s" % write_report(rec, report, started))
    return code


if __name__ == "__main__":
    sys.exit(main())
