#!/usr/bin/env python3
"""쓰기 전 검사 — doc-writer 내용 명세(.md)의 공통 장 제목·캡션 표기·일자 꼴·참조·남은 자리를 본다.

한/글을 띄우지 않는다. 문서 종류·과제 값은 모른다 — 표기 규칙은 기본값(아래)이고 과제마다 --rules 로 바꾼다.

    python check_spec.py <명세.md> [--rules 규칙.json] [--json 보고.json] [--quiet]

판정
  오류  json 머리 없음·깨짐 · 채우지 않은 과제 값 ${…}(new_spec) · 없는 캡션·절을 가리키는 {{표:}}·{{그림:}}·{{절:}}·{{쪽:}}·{{절쪽:}} 참조 · 같은 캡션 글자가 두 번(참조가 갈림)
  경고  장 제목·절 제목·캡션의 표기 변형(예: '개 요' → '개요') · 절 제목과 어긋난 캡션(비정부문서 절의 '정부문서' 표)
        · 끝 마침표 일자 · figure_frame 없음 · 채우지 않은 <자리> · 빈 keys 값
  참고  '>' 미작성 줄 수(작성 필요로 보고됨)
종료코드: 0 = 오류 없음, 1 = 오류 있음, 2 = 읽지 못함.

기본 규칙(P-208 D-141 — 공통 표기): 1장 '개요', 2장 '관련 문서', 2장 아래 '정부문서'·'비정부문서', 캡션은 띄어 쓴 꼴
('적용범위 식별'·'관련 기관'·'문서 요약'), 일자 끝 마침표 없음(2023.04.12). 규칙 파일은 같은 이름의 키로 덮는다.
"""
import argparse
import collections
import json
import re
import sys

DEFAULT_RULES = {
    "chapter_titles": {"1": "개요", "2": "관련 문서"},
    "heading_variants": {"개 요": "개요", "관련문서": "관련 문서", "정부 문서": "정부문서", "비정부 문서": "비정부문서",
                         "체계개요": "체계 개요"},
    "caption_variants": {"적용범위식별": "적용범위 식별", "관련기관": "관련 기관", "문서요약": "문서 요약",
                         "체계개발개요": "체계 개발 개요", "정부 문서": "정부문서", "비정부 문서": "비정부문서"},
    "paired_captions": [["정부문서", "비정부문서"]],
    "date_trailing_period": False,
    "require_figure_frame": True,
}
JSON_HEAD = re.compile(r"```json[ \t]*\r?\n(.*?)\r?\n```", re.S)
HEAD = re.compile(r"^(#{1,7})[ \t]+(\S.*)$")
FIG = re.compile(r"^\s*!\[([^\]]*)\]\(")
REF = re.compile(r"\{\{(표|그림|절|쪽|절쪽):([^{}]*)\}\}")
DATE_FULL = re.compile(r"(?<![\d.])(\d{4})\.(\d{1,2})\.(\d{1,2})(\.)?(?![\d])")
DATE_MONTH = re.compile(r"(?<![\d.])(\d{4})\.(\d{1,2})\.(?![\d])")
FACT_VAR = re.compile(r"\$\{[^{}\n]{1,80}\}")
SLOT = re.compile(r"<(?!br>|/?[A-Za-z]+>)([^<>|\s][^<>|\n]{0,18}[^<>|\s]|[^<>|\s])>|〈[^〈〉\n]{1,20}〉")   # 채우지 않은 <장비명>·〈장비명〉 — <br>·태그·'< 제목 >' 은 아님


def load_rules(path=None):
    rules = json.loads(json.dumps(DEFAULT_RULES))
    if path:
        with open(path, encoding="utf-8") as f:
            user = json.load(f)
        if not isinstance(user, dict):
            raise ValueError("규칙 파일은 {키: 값} 이어야 한다")
        rules.update(user)
    return rules


def parse(text):
    """명세 글 → (머리 dict 또는 None, 머리 오류, 본문 줄 [(줄 번호, 글)]). 본문은 json 머리 뒤, <!-- --> 주석 뺌."""
    m = JSON_HEAD.search(text)
    if not m:
        return None, "명세에 ```json 머리가 없다", []
    try:
        head = json.loads(m.group(1))
    except ValueError as e:
        return None, "json 머리 오류: %s" % e, []
    if not isinstance(head, dict):
        return None, "json 머리는 {이름: 값} 이어야 한다", []
    start = text.count("\n", 0, m.end()) + 1
    body = text[m.end():]
    body = re.sub(r"<!--.*?-->", lambda x: "\n" * x.group(0).count("\n"), body, flags=re.S)
    return head, None, [(start + k, ln.rstrip()) for k, ln in enumerate(body.split("\n"))]


def _strings(v):
    if isinstance(v, str):
        yield v
    elif isinstance(v, list):
        for x in v:
            yield from _strings(x)
    elif isinstance(v, dict):
        for x in v.values():
            yield from _strings(x)


def check_text(text, rules=None):
    rules = rules or load_rules()
    rep = {"errors": [], "warnings": [], "info": {}}
    err, warn = rep["errors"], rep["warnings"]
    head, herr, lines = parse(text)
    if herr:
        err.append({"check": "json 머리", "detail": herr})
        return rep
    # 블록 모으기 — 제목(번호를 세어 둠)·캡션
    counters = [0] * 8
    heads, caps, need = [], [], 0
    cur_head = None
    for no, ln in lines:
        h = HEAD.match(ln)
        if h:
            lv = len(h.group(1))
            counters[lv] += 1
            for k in range(lv + 1, 8):
                counters[k] = 0
            num = ".".join(str(counters[k]) for k in range(1, lv + 1))
            cur_head = {"line": no, "level": lv, "num": num, "text": h.group(2).strip()}
            heads.append(cur_head)
            continue
        if ln.startswith("표:"):
            caps.append({"line": no, "kind": "표", "text": ln[2:].strip(), "under": cur_head})
            continue
        f = FIG.match(ln)
        if f and f.group(1).strip():
            caps.append({"line": no, "kind": "그림", "text": f.group(1).strip(), "under": cur_head})
            continue
        if ln.lstrip().startswith(">"):
            need += 1
    rep["info"] = {"headings": len(heads), "tables": sum(c["kind"] == "표" for c in caps),
                   "figures": sum(c["kind"] == "그림" for c in caps), "need": need}
    # 장 제목
    for h in heads:
        if h["level"] == 1 and h["num"] in rules.get("chapter_titles", {}):
            want = rules["chapter_titles"][h["num"]]
            if h["text"] != want:
                warn.append({"check": "장 제목 표기", "line": h["line"], "num": h["num"], "text": h["text"], "want": want})
        elif h["text"] in rules.get("heading_variants", {}):
            warn.append({"check": "절 제목 표기", "line": h["line"], "num": h["num"], "text": h["text"],
                         "want": rules["heading_variants"][h["text"]]})
    # 캡션 표기·겹침·절과 어긋남
    for c in caps:
        if c["text"] in rules.get("caption_variants", {}):
            warn.append({"check": "캡션 표기", "line": c["line"], "kind": c["kind"], "text": c["text"],
                         "want": rules["caption_variants"][c["text"]]})
    seen = collections.defaultdict(list)
    for c in caps:
        seen[(c["kind"], c["text"])].append(c["line"])
    for (kind, t), at in seen.items():
        if len(at) > 1:
            err.append({"check": "같은 캡션 글자가 여러 번", "kind": kind, "text": t, "lines": at[:6]})
    for pair in rules.get("paired_captions", []):
        a, b = pair
        for c in caps:
            under = (c["under"] or {}).get("text", "")
            if c["text"] == a and b in under:
                warn.append({"check": "절 제목과 어긋난 캡션", "line": c["line"], "text": c["text"], "heading": under, "want": b})
            elif c["text"] == b and a in under and b not in under:
                warn.append({"check": "절 제목과 어긋난 캡션", "line": c["line"], "text": c["text"], "heading": under, "want": a})
    # 채우지 않은 과제 값(new_spec 의 ${경로}) — 그대로 쓰면 문서에 '${…}' 글자가 찍힌다
    for no, ln in lines:
        for m in FACT_VAR.finditer(ln):
            err.append({"check": "채우지 않은 과제 값", "line": no, "text": m.group(0)})
    # 참조
    cap_names = {(c["kind"], c["text"]) for c in caps}
    head_names = {h["text"] for h in heads}
    for no, ln in lines:
        for m in REF.finditer(ln):
            kind, name = m.group(1), m.group(2).strip()
            ok = (kind, name) in cap_names if kind in ("표", "그림") else name in head_names
            if not ok:
                err.append({"check": "없는 대상을 가리키는 참조", "line": no, "ref": m.group(0)})
    # 일자 꼴 — json 머리 값과 본문
    texts = [("json", s) for s in _strings(head)] + [("본문 %d" % no, ln) for no, ln in lines]
    if not rules.get("date_trailing_period", False):
        for where, s in texts:
            for m in DATE_FULL.finditer(s):
                if m.group(4):
                    warn.append({"check": "끝 마침표 일자", "where": where, "text": m.group(0)})
            for m in DATE_MONTH.finditer(s):
                if not DATE_FULL.match(s, m.start()):
                    warn.append({"check": "끝 마침표 일자", "where": where, "text": m.group(0)})
    # 머리 키
    if rules.get("require_figure_frame", True) and rep["info"]["figures"] and "figure_frame" not in head:
        warn.append({"check": "figure_frame 없음", "detail": "캡션 달린 그림 %d개 — 그림 바깥 여백·캡션 너비가 문서마다 달라진다" % rep["info"]["figures"]})
    for k, v in (head.get("keys") or {}).items():
        if v in ("", None, []) or (isinstance(v, list) and all(x in ("", None) for x in v)):
            warn.append({"check": "빈 keys 값", "key": k})
    for where, s in texts:
        for m in SLOT.finditer(s):
            warn.append({"check": "채우지 않은 자리", "where": where, "text": m.group(0)})
    return rep


def summary(rep, path):
    i = rep["info"]
    out = ["# 명세 검사 — %s" % path, "",
           "- 제목 %s · 표 %s · 그림 %s · 미작성 '>' 줄 %s" % (i.get("headings", "-"), i.get("tables", "-"), i.get("figures", "-"), i.get("need", "-")),
           "- **오류 %d · 경고 %d**" % (len(rep["errors"]), len(rep["warnings"])), ""]
    for name, rows in (("오류", rep["errors"]), ("경고", rep["warnings"])):
        if rows:
            out.append("## %s" % name)
            groups = collections.OrderedDict()
            for r in rows:
                groups.setdefault(r["check"], []).append(r)
            for chk, rs in groups.items():
                out.append("- %s: %d" % (chk, len(rs)))
                for r in rs[:8]:
                    out.append("  - " + ", ".join("%s=%s" % (k, v) for k, v in r.items() if k != "check"))
            out.append("")
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description="내용 명세 쓰기 전 검사(공통 장·캡션·일자·참조)")
    ap.add_argument("spec")
    ap.add_argument("--rules", help="표기 규칙 json(기본값 위에 덮음)")
    ap.add_argument("--json", help="보고 JSON 을 쓸 경로")
    ap.add_argument("--quiet", action="store_true", help="요약 줄만")
    a = ap.parse_args(argv)
    try:
        with open(a.spec, "rb") as f:
            text = f.read().decode("utf-8-sig")
        rules = load_rules(a.rules)
    except (OSError, UnicodeDecodeError, ValueError) as e:
        print("읽지 못함: %s" % e, file=sys.stderr)
        return 2
    rep = check_text(text, rules)
    rep["spec"] = a.spec
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(rep, f, ensure_ascii=False, indent=1)
    s = summary(rep, a.spec)
    print("\n".join(s.split("\n")[:4]) if a.quiet else s)
    return 1 if rep["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
