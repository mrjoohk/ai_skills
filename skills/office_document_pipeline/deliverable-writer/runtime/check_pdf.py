#!/usr/bin/env python3
"""쓴 뒤 검사 — 문서 PDF(평문)에서 목차·표목차·그림목차 쪽, 남은 자리표시, 빈 쪽, 겹친 캡션, 앞부분 일자 꼴을 본다.

한/글의 '쓰기 통과'나 도구의 '쪽 다름 0' 은 문서가 맞다는 뜻이 아니다(P-181: 표목차 606 중 66 이 틀렸는데 도구가 못 잡음).
이 검사는 PDF 에 실제로 찍힌 글자로 견준다 — 목차 줄의 쪽 번호와 본문에서 그 캡션·제목이 나오는 쪽.

    python check_pdf.py <문서.pdf> [--front N] [--json 보고.json] [--quiet]

  --front N   본문 1쪽 앞의 쪽 수(표지·이력서·목차). 주지 않으면 목차 항목과 본문 쪽을 맞춰 스스로 정한다.

판정
  오류  목차 쪽이 실제와 다름 · 본문에 남은 {{…}} / '작성 필요' / 부분 미리보기 표지 · 목차 항목을 본문에서 못 찾음
  경고  글자 없는 쪽(그림만 있을 수 있음) · 같은 캡션이 여러 쪽 · 목차에 없는 캡션 번호 · 앞부분 일자 끝 마침표 꼴 섞임
종료코드: 0 = 오류 없음, 1 = 오류 있음, 2 = 읽지 못함(보호 PDF·손상·pypdf 없음).

문서 글자는 보고에 짧은 제목 조각(30자)만 남긴다. 보호(DocuRay) PDF 는 읽지 않는다 — 평문 열람 사본(브리지 pdf plaintext:true)으로 검사한다.
"""
import argparse
import collections
import json
import re
import sys

LEADER = re.compile(r"^(?P<text>.*?)[\s·∙.…]*[·∙.…]{3,}[\s·∙.…]*(?P<page>\d{1,4})\s*$")
CAP_ENTRY = re.compile(r"^(?P<kind>표|그림)\s*(?P<num>\d+)\s*[.:]?\s+(?P<title>.+)$")
HEAD_ENTRY = re.compile(r"^(?P<num>\d+(?:\.\d+)*\.?)\s+(?P<title>\S.*)$")
LEFTOVER = [(re.compile(r"\{\{[^{}\n]{0,40}\}\}"), "남은 자리표시 {{…}}"),
            (re.compile(r"작성\s*필요"), "'작성 필요' 표지"),
            (re.compile(r"부분\s*미리보기"), "부분 미리보기 표지"),
            (re.compile(r"〔(?:표|그림):"), "없는 표·그림 참조 표지")]
DATE = re.compile(r"(?<!\d)(\d{4})\.\s?(\d{1,2})\.(?:\s?(\d{1,2}))?(\.)?(?!\d)")
CAPLINE = re.compile(r"^(표|그림)\s*(\d+)(?!\d)\s*[.:]?\s*(\S.*)?$")


PAGE_NO_LINE = re.compile(r"^\s*[-–—]\s*\d{1,4}\s*[-–—]\s*$")      # '- 7 -' — '- 1'(캡션 끝)은 아님
BARE_NO_LINE = re.compile(r"^\s*\d{1,4}\s*$")                     # '7' — 쪽의 맨 첫 줄·맨 끝 줄일 때만 쪽 번호로 본다


def norm(s):
    return re.sub(r"[^0-9A-Za-z가-힣()_/.:]+", "", s)


def norm_page(text):
    """쪽 글자 → 견줄 꼴. 머리·꼬리(앞 4줄·끝 3줄)의 쪽 번호만 있는 줄('- 7 -')은 뺀다 — 붙여 쓰면 다음 줄의 장 번호와
    붙어 '72.관련문서' 가 된다. 본문의 '- 1'·'1' 같은 줄(나뉜 캡션 끝 '객체 삭제 1')은 남긴다."""
    lines = text.split("\n")
    last = len(lines) - 1
    edge = set(range(min(4, len(lines)))) | set(range(max(0, len(lines) - 3), len(lines)))

    def page_no(k, ln):
        return (k in edge and PAGE_NO_LINE.match(ln)) or (k in (0, last) and BARE_NO_LINE.match(ln))
    return norm("\n".join(ln for k, ln in enumerate(lines) if not page_no(k, ln)))


def short(s, n=30):
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= n else s[:n] + "…"


def read_pages(path):
    with open(path, "rb") as f:
        head = f.read(16)
    if not head.startswith(b"%PDF-"):
        raise ValueError("평문 PDF 가 아니다(머리 %r) — 보호 PDF 는 평문 열람 사본으로 검사한다" % head[:11])
    import pypdf  # noqa: E402  (필요할 때만)
    r = pypdf.PdfReader(path, strict=False)
    texts, has_img = [], []
    for p in r.pages:
        try:
            texts.append(p.extract_text() or "")
        except Exception:                                   # 쪽 하나가 깨져도 나머지는 본다
            texts.append("")
        try:
            res = p.get("/Resources") or {}
            xo = res.get("/XObject") if hasattr(res, "get") else None
            has_img.append(bool(xo))
        except Exception:
            has_img.append(False)
    return texts, has_img


def toc_entries(texts, scan_upto):
    """앞부분 쪽에서 목차 줄을 모은다 → (목차 쪽 집합, 항목 목록). 긴 제목이 두 줄로 나뉜 것은 이어 붙인다."""
    toc_pages, entries = set(), []
    for i in range(min(scan_upto, len(texts))):
        lines = [ln.strip() for ln in texts[i].split("\n") if ln.strip()]
        hits, carry = [], ""
        for ln in lines:
            m = LEADER.match(ln)
            if not m:
                carry = ln if (CAP_ENTRY.match(ln) or HEAD_ENTRY.match(ln)) else ""
                continue
            text = (carry + " " + m.group("text")).strip() if carry and not (CAP_ENTRY.match(m.group("text").strip()) or HEAD_ENTRY.match(m.group("text").strip())) else m.group("text").strip()
            carry = ""
            hits.append((text, int(m.group("page"))))
        if len(hits) >= 3:
            toc_pages.add(i)
            for text, pg in hits:
                c = CAP_ENTRY.match(text)
                if c:
                    entries.append({"kind": c.group("kind"), "num": int(c.group("num")), "title": c.group("title").strip(),
                                    "page": pg, "toc_page": i + 1})
                    continue
                h = HEAD_ENTRY.match(text)
                if h:
                    entries.append({"kind": "제목", "num": h.group("num").rstrip("."), "title": h.group("title").strip(),
                                    "page": pg, "toc_page": i + 1})
    return toc_pages, entries


def find_hits(e, body_norm, body_lines, body_idx):
    t = norm(e["title"])
    if e["kind"] in ("표", "그림"):
        pat = re.compile(r"(?<!\d)%s%d%s" % (e["kind"], e["num"], re.escape(t))) if t else None
        hit = [body_idx[k] for k, b in enumerate(body_norm) if pat and pat.search(b)]
        if not hit:
            pat = re.compile(r"(?<!\d)%d%s" % (e["num"], re.escape(t)))
            hit = [body_idx[k] for k, b in enumerate(body_norm) if pat.search(b)]
        if not hit and len(t) >= 3:                        # 글자가 깨진 쪽 — 번호로 시작하고 끝 글자가 같은 줄
            hit = [body_idx[k] for k, ls in enumerate(body_lines)
                   if any(re.match(r"^\D{0,3}%d(?!\d)" % e["num"], l) and l.endswith(t[-3:]) for l in ls)]
        return hit
    # 제목: 줄 머리에서 '번호 + 제목 앞 12자'. PDF 글자 뽑기는 제목을 낱말마다 줄로 나누기도 하므로('3. 소프트웨어 / 설계시 /
    # 고려사항') 필요한 길이가 될 때까지 10줄까지 이어 본다. 쪽 전체에서 찾으면 앞 줄 끝 숫자가 번호에 붙거나(10 + 3.2.1)
    # 요약표의 같은 번호를 잡는다.
    want = norm(e["num"]).rstrip(".")
    t12 = t[:12]
    need = len(want) + 1 + len(t12)
    hit = []
    for k, ls in enumerate(body_lines):
        for j, first in enumerate(ls):
            if not first.startswith(want):
                continue
            s = first
            for nxt in ls[j + 1:j + 10]:
                if len(s) >= need:
                    break
                s += nxt
            if s[len(want):].lstrip(".").startswith(t12):
                hit.append(body_idx[k])
                break
    return hit


def check(path, front=None):
    texts, has_img = read_pages(path)
    rep = check_texts(texts, has_img, front)
    rep["pdf"] = path
    return rep


def check_texts(texts, has_img=None, front=None):
    """쪽 글자 목록으로 검사한다(시험·다른 추출기에서도 쓴다). front = 본문 1쪽 앞의 쪽 수(None 이면 스스로 정함)."""
    has_img = has_img if has_img is not None else [False] * len(texts)
    n = len(texts)
    toc_pages, entries = toc_entries(texts, max(10, n // 2))
    body_from = (max(toc_pages) + 1) if toc_pages else 0
    body_idx = list(range(body_from, n))
    body_norm = [norm_page(texts[i]) for i in body_idx]
    body_lines = [[norm(l) for l in texts[i].split("\n")] for i in body_idx]
    for e in entries:
        e["hits"] = find_hits(e, body_norm, body_lines, body_idx)       # 0 부터 센 PDF 쪽 번호
    if front is None:                                       # 본문 1쪽의 PDF 위치 = 가장 많은 (찾은 쪽 − 목차 쪽) 값
        cnt = collections.Counter(h - (e["page"] - 1) for e in entries if len(e["hits"]) == 1 for h in e["hits"])
        front = cnt.most_common(1)[0][0] if cnt else body_from
    rep = {"pdf": None, "pages": n, "front": front, "toc_pages": sorted(p + 1 for p in toc_pages),
           "entries": dict(collections.Counter(e["kind"] for e in entries)), "errors": [], "warnings": []}
    ok = collections.Counter()
    bad = collections.defaultdict(list)
    for e in entries:
        want = e["page"] - 1 + front
        label = "%s %s" % (e["kind"], e["num"]) if e["kind"] != "제목" else "제목 %s" % e["num"]
        if not e["hits"]:
            rep["errors"].append({"check": "목차 항목을 본문에서 못 찾음", "item": label, "title": short(e["title"]), "toc_page": e["page"]})
        elif want in e["hits"]:
            ok[e["kind"]] += 1
        else:
            real = min(e["hits"], key=lambda h: abs(h - want)) - front + 1
            bad[e["kind"]].append((label, e["page"], real))
            rep["errors"].append({"check": "목차 쪽이 실제와 다름", "item": label, "title": short(e["title"]), "toc_page": e["page"], "real_page": real})
        if e["kind"] in ("표", "그림") and len(e["hits"]) > 1:
            rep["warnings"].append({"check": "같은 캡션이 여러 쪽", "item": label, "title": short(e["title"]),
                                    "pages": [h - front + 1 for h in e["hits"][:5]]})
    rep["toc_ok"] = dict(ok)
    rep["toc_bad"] = {k: len(v) for k, v in bad.items()}
    rep["toc_bad_shift"] = dict(collections.Counter("%s %+d" % (k, t - r) for k, v in bad.items() for _, t, r in v))
    # 목차에 없는 캡션 번호(본문 줄 머리의 '표 N' / '그림 N')
    listed = {(e["kind"], e["num"]) for e in entries if e["kind"] in ("표", "그림")}
    if listed:
        seen = collections.defaultdict(set)
        for i in body_idx:
            for ln in texts[i].split("\n"):
                m = CAPLINE.match(ln.strip())
                if m and m.group(3):
                    seen[(m.group(1), int(m.group(2)))].add(i - front + 1)
        maxn = {k: max(nm for kk, nm in listed if kk == k) for k in ("표", "그림") if any(kk == k for kk, _ in listed)}
        extra = sorted(k for k in seen if k not in listed and k[0] in maxn and k[1] > maxn[k[0]])
        for k in extra[:20]:
            rep["warnings"].append({"check": "목차에 없는 캡션 번호", "item": "%s %d" % k, "pages": sorted(seen[k])[:5]})
    # 남은 자리표시 — 모든 쪽
    for i, t in enumerate(texts):
        for rx, what in LEFTOVER:
            for m in rx.finditer(t):
                rep["errors"].append({"check": what, "page_pdf": i + 1, "text": short(m.group(0), 40)})
    # 글자 없는 쪽(본문) — 빈 쪽에도 머리말·꼬리말·쪽 번호는 찍히므로, 본문 쪽 절반 이상에 되풀이되는 줄과 쪽 번호를 빼고 본다
    line_freq = collections.Counter(s for i in body_idx for s in {ln.strip() for ln in texts[i].split("\n") if ln.strip()})
    running = {s for s, c in line_freq.items() if len(body_idx) >= 2 and c >= max(2, len(body_idx) / 2)}
    for i in body_idx:
        rest = [ln.strip() for ln in texts[i].split("\n")
                if ln.strip() and ln.strip() not in running and not PAGE_NO_LINE.match(ln) and not BARE_NO_LINE.match(ln)]
        if not rest:
            rep["warnings"].append({"check": "글자 없는 쪽" + (" (그림 있음)" if has_img[i] else ""),
                                    "page": (i - front + 1) if i >= front else "본문 앞", "page_pdf": i + 1})
    # 앞부분(목차 앞까지) 일자 꼴 — 끝 마침표 있는 꼴과 없는 꼴이 섞였는지
    first_toc = min(toc_pages) if toc_pages else min(3, n)
    forms = collections.Counter()
    for i in range(first_toc):
        for m in DATE.finditer(texts[i]):
            if m.group(3):
                forms["끝 마침표" if m.group(4) else "마침표 없음"] += 1
    rep["front_dates"] = dict(forms)
    if len(forms) > 1:
        rep["warnings"].append({"check": "앞부분 일자 끝 마침표 꼴 섞임", "forms": dict(forms)})
    return rep


def summary(rep):
    out = ["# PDF 검사 — %s" % rep["pdf"], "",
           "- 쪽 %d · 본문 1쪽 = PDF %d쪽 · 목차 쪽 %s" % (rep["pages"], rep["front"] + 1, _span(rep["toc_pages"])),
           "- 목차 항목 %s · 맞음 %s · 다름 %s%s" % (rep["entries"], rep["toc_ok"], rep["toc_bad"],
                                                 (" (목차−실제 %s)" % rep["toc_bad_shift"]) if rep["toc_bad"] else ""),
           "- 앞부분 일자 꼴 %s" % (rep["front_dates"] or "없음"),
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


def _span(pages):
    return "%d~%d" % (pages[0], pages[-1]) if pages else "없음"


def main(argv=None):
    ap = argparse.ArgumentParser(description="문서 PDF 쓴 뒤 검사(목차 쪽·남은 자리표시·빈 쪽·캡션)")
    ap.add_argument("pdf")
    ap.add_argument("--front", type=int, help="본문 1쪽 앞의 쪽 수(기본: 스스로 정함)")
    ap.add_argument("--json", help="보고 JSON 을 쓸 경로")
    ap.add_argument("--quiet", action="store_true", help="요약 줄만")
    a = ap.parse_args(argv)
    try:
        rep = check(a.pdf, a.front)
    except ImportError:
        print("pypdf 가 없다 — python -m pip install pypdf", file=sys.stderr)
        return 2
    except (OSError, ValueError) as e:
        print("읽지 못함: %s" % e, file=sys.stderr)
        return 2
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(rep, f, ensure_ascii=False, indent=1)
    text = summary(rep)
    print("\n".join(text.split("\n")[:6]) if a.quiet else text)
    return 1 if rep["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
