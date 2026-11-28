#!/usr/bin/env python3
"""시작 명세 만들기 — 공통 템플릿 + 문서 종류 기본값 + 과제 값(project_facts.json) → doc-writer 내용 명세(.md).

같은 과제 값 파일 하나에서 모든 산출물의 표지·이력서·1·2장이 같은 꼴·같은 값으로 나온다(P-207 문제 G).
과제 값은 프로젝트에 두고, 이 스킬에는 과제 낱말이 없다.

    python new_spec.py --type SRS --facts project_facts.json [--out 명세.md] [--template common.md] [--force]
    python new_spec.py --list                                   문서 종류 목록

  --out    기본 = facts.writer.spec_dir(기본 output_docs/{type}) / {type}_spec.md. 있는 파일은 --force 없이 덮지 않는다.
  출력 명세의 json 머리: template·out·table_style·style_para·figure_frame·cover_picture·keys·revision (front 바꾸기는 쓰지 않는다).
  일자는 끝 마침표를 뗀다(2023.04.12. → 2023.04.12, 2026.10. → 2026.10) — P-208 D-141. 결재란 '2024. 10.' 꼴은 그대로 둔다.
  값이 없는 곳은 '> …' 미작성 줄(doc-writer 가 '※ 작성 필요:' 로 씀, 표 안은 '작성 필요' 칸)로 남는다 — check_spec·doc-writer 가 보고한다.
  관련 문서 중 ask 표시(과제 고유 문서)는 documents.<종류>.cite 에 답이 없으면 넣지 않고 '확인 필요'로 알린다 — 사용자에게 묻는다.

끝 코드: 0 = 만듦, 1 = 만들었지만 채우지 못한 과제 값(${…})이 있음, 2 = 입력 오류·덮어쓰기 거절.
"""
import argparse
import datetime
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TEMPLATES = HERE.parent / "templates"
VAR = re.compile(r"\$\{([^{}:\s]+)\}")
LINE_DIR = re.compile(r"^\$\{(rows|list|paras|figure|header|docrows|need):([^{}]*)\}\s*$")
DOC_COL_FIELD = {"구분": "category", "문서번호": "number", "문서명": "title", "버전": "version", "개정일자": "date", "발행처": "publisher"}
KEY_ORDER = ["{{문서명}}", "{{문서영문명}}", "{{문서번호}}", "{{제정일자}}", "{{개정일자}}", "{{과제명}}", "{{버전}}", "{{작성기관}}",
             "{{발행일자}}", "{{작성자}}", "{{검토자}}", "{{승인자}}", "{{결재일자}}"]
DEFAULT_SLOTS = {"{{발행일자}}": 3, "{{작성자}}": 1, "{{검토자}}": 2, "{{승인자}}": 1, "{{결재일자}}": 4}
NEED = "작성 필요"


class FactsError(ValueError):
    pass


class Slot(dict):
    """값이 없는 되풀이 항목 — 어떤 키든 '<키>' 자리 글자를 준다(check_spec 이 채우지 않은 자리로 알린다)."""
    def __contains__(self, k):
        return True

    def __getitem__(self, k):
        return "<%s>" % k

    def get(self, k, default=None):
        return "<%s>" % k


def date_clean(v):
    """'2023.04.12.' → '2023.04.12', '2026.10.' → '2026.10' (공통 표기 — 끝 마침표 없음). 결재란 '2024. 10.' 은 그대로."""
    if not isinstance(v, str):
        return v
    s = v.strip()
    if re.fullmatch(r"\d{4}\.\d{1,2}(\.\d{1,2})?\.", s):
        return s[:-1]
    return s


def get(ctx, path):
    cur = ctx
    for part in path.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return None
    return cur


def text(v):
    if v is None:
        return None
    if isinstance(v, list):
        return "<br>".join(str(x) for x in v if x is not None)
    return str(v)


def fill(s, ctx):
    """줄 안의 ${경로} 를 값으로. 값이 없거나 글자가 아니면(목록 포함) 그대로 둔다 → check_spec 오류."""
    def rep(m):
        v = get(ctx, m.group(1))
        return text(v) if isinstance(v, (str, int, float)) else m.group(0)
    return VAR.sub(rep, s)


def need(what):
    """'>' 미작성 줄 — doc-writer 가 '※ 작성 필요:' 를 앞에 붙여 쓰므로 그 말을 다시 적지 않는다(P-212 실측)."""
    return "> %s" % what


def cell(v):
    t = text(v)
    return (t if t not in (None, "") else "").replace("|", "∣").replace("\n", "<br>")


def ref_name(r):
    return r.get("number") if r.get("number") not in (None, "", "-") else r.get("title", "")


def select_related(items, doc_type, cite):
    """관련 문서 목록 → (넣을 줄, 물어볼 후보). only = 인용할 수 있는 문서 종류(앞선 문서만).
    ask = 과제 고유 문서 — 문서마다 사용자에게 묻는다: documents.<종류>.cite(문서번호·문서명 목록)에 있으면 넣고,
    cite 가 없으면 넣지 않고 후보로 돌려준다(cite 가 [] 이면 '묻고 아무것도 안 넣기로 함' — 후보로도 안 남는다)."""
    rows, asked = [], []
    for r in items:
        if r.get("only") and doc_type not in r["only"]:
            continue
        if r.get("ask"):
            if cite is None:
                asked.append(r)
                continue
            if ref_name(r) not in cite and r.get("title") not in cite:
                continue
        rows.append(r)
    return rows, asked


def expand_line(kind, arg, ctx, doc_type):
    if kind == "need":
        return [need(arg.strip())]
    if kind == "header":
        cols = get(ctx, arg) or []
        return ["| %s |" % " | ".join(cols), "|%s" % ("---|" * len(cols))]
    if kind == "docrows":
        cols = get(ctx, "doc.related_docs_columns") or []
        rows, asked = select_related(get(ctx, arg) or [], doc_type, get(ctx, "doc.cite"))
        ctx.setdefault("_asks", []).extend(asked)
        out = ["| %s |" % " | ".join(cell(date_clean(r.get(DOC_COL_FIELD.get(c, c))) if c == "개정일자" else r.get(DOC_COL_FIELD.get(c, c)))
                                     for c in cols) for r in rows]
        if not out:
            out = ["| %s |" % " | ".join([NEED] + [""] * (len(cols) - 1))]
        if asked:                                          # 과제 고유 문서 — 참조할지 사용자에게 묻고 documents.<종류>.cite 에 적는다
            out += ["", need("참조할 문서를 사용자에게 확인한다(documents.%s.cite) — 후보: %s" % (
                doc_type, ", ".join(ref_name(r) for r in asked)))]
        return out
    path, _, keys = arg.partition(":")
    val = get(ctx, path)
    if kind == "rows":
        ks = keys.split("|")
        if not val:
            return ["| %s |" % " | ".join([NEED] + [""] * (len(ks) - 1))]
        def one(k, n, r):                                  # # = 순번, =글자 = 그 글자 그대로(고정 칸)
            if k == "#":
                return str(n)
            if k.startswith("="):
                return cell(k[1:])
            return cell(r.get(k))
        return ["| %s |" % " | ".join(one(k, n, r) for k in ks) for n, r in enumerate(val, 1)]
    if not val:
        return [need("%s — project_facts.json 에 채운다" % path)]
    if kind == "list":
        return ["- %s" % fill(str(x), ctx) for x in (val if isinstance(val, list) else [val])]
    if kind == "paras":
        out = []
        for x in (val if isinstance(val, list) else [val]):
            out += [fill(str(x), ctx), ""]
        return out[:-1]
    if kind == "figure":
        size = val.get("size")
        sz = (' "%sx%s"' % (size[0], size[1])) if isinstance(size, list) and len(size) == 2 else ""
        return ["![%s](%s%s)" % (val.get("caption", ""), val.get("file", ""), sz)]
    raise FactsError("모르는 자리: %s" % kind)


def summary_rows(doc):
    rows = [("개요", doc["summary_ch1"]), ("관련 문서", doc["summary_ch2"])] + [(t, s) for t, s in doc.get("chapters", [])]
    out = ["| {{절:%s}} | %s |" % (t, cell(s)) for t, s in rows]
    if doc.get("appendix"):
        out.append("| 부록 | %s |" % cell(doc["appendix"]))
    return out


def chapters(doc):
    out = []
    for t, s in doc.get("chapters", []):
        out += ["# %s" % t, "", need("%s — %s" % (t, s)), ""]
    return out[:-1]


PART = re.compile(r"^%%\[(\w+)\]\s*$")
EACH = re.compile(r"^\$\{each:([^{}:\s]+)\}$")


def type_parts(text):
    """문서 종류 템플릿 templates/<종류>.md → {'identifier': 글, 'body': 글}. '%%[이름]' 줄이 부분을 나눈다."""
    parts, cur = {}, None
    for ln in (text or "").splitlines():
        m = PART.match(ln)
        if m:
            cur = m.group(1)
            parts[cur] = []
            continue
        if cur:
            parts[cur].append(ln)
    return {k: "\n".join(v) for k, v in parts.items()}


def render(template_text, ctx, doc, doc_type, parts=None, _depth=0):
    parts = parts or {}
    out = []
    lines = template_text.splitlines()
    k = 0
    while k < len(lines):
        ln = lines[k]
        k += 1
        if ln.startswith("%%"):
            continue
        s = ln.strip()
        me = EACH.match(s)
        if me:                                              # ${each:경로} … ${end} — 목록 항목마다 되풀이(${item.키})
            block = []
            while k < len(lines) and lines[k].strip() != "${end}":
                block.append(lines[k])
                k += 1
            k += 1
            items = get(ctx, me.group(1))
            if not items:
                out.append(need("%s — project_facts.json 에 채운다(항목마다 아래 절이 하나씩 생긴다)" % me.group(1)))
                items = [Slot()]
            for it in items:
                sub = dict(ctx, item=it)
                out += render("\n".join(block), sub, doc, doc_type, parts, _depth + 1).rstrip("\n").split("\n") + [""]
            continue
        if s == "${summary}":
            out += summary_rows(doc)
            continue
        if s == "${identifier}":                            # 1.3 의 식별자 절 본문 — 문서 종류 템플릿, 없으면 작성 필요
            if parts.get("identifier") and _depth == 0 and not parts.get("_in"):
                out += render(parts["identifier"], ctx, doc, doc_type, parts, 1).rstrip("\n").split("\n")
            else:
                out.append(need("이 문서의 식별자 부여 규칙과 구분표 — 문서 종류 템플릿 templates/%s.md 의 %%%%[identifier]" % doc_type))
            continue
        if s == "${chapters}":                              # 3장부터 — 문서 종류 템플릿 본문, 없으면 장 뼈대
            if parts.get("body") and _depth == 0 and not parts.get("_in"):
                out += render(parts["body"], ctx, doc, doc_type, parts, 1).rstrip("\n").split("\n")
            else:
                out += chapters(doc)
            continue
        m = LINE_DIR.match(s)
        if m:
            out += expand_line(m.group(1), m.group(2), ctx, doc_type)
            continue
        out.append(fill(ln, ctx))
    body = "\n".join(out)
    return re.sub(r"\n{3,}", "\n\n", body).strip() + "\n"


def doc_values(types, facts, doc_type):
    if doc_type not in types["types"]:
        raise FactsError("모르는 문서 종류 %s — 있는 것: %s" % (doc_type, ", ".join(types["types"])))
    doc = dict(types["common"])
    doc.update(types["types"][doc_type])
    over = (facts.get("documents") or {}).get(doc_type) or {}
    doc.update({k: v for k, v in over.items() if k not in ("revision",)})
    doc["type"] = doc_type
    doc.setdefault("abbr", doc_type)
    doc["security"] = list(doc.get("security") or []) + list(doc.get("security_extra") or [])
    return doc, over


def slots(facts):
    s = dict(DEFAULT_SLOTS)
    s.update((facts.get("writer") or {}).get("key_slots") or {})
    return s


def fit(values, n):
    vals = [v for v in (values if isinstance(values, list) else [values]) if v is not None]
    return (vals + [""] * n)[:n]


def build_head(facts, doc, over, doc_type, out_hwpx):
    w = facts.get("writer") or {}
    p = facts.get("project") or {}
    ppl = facts.get("people") or {}
    if not w.get("template"):
        raise FactsError("project_facts.json writer.template(한/글 템플릿 경로)이 없다")
    rev = [[date_clean(r[0]) if r else ""] + list(r[1:]) for r in (over.get("revision") or [])]
    n = slots(facts)
    keys = {
        "{{문서명}}": doc.get("name", ""),
        "{{문서영문명}}": doc.get("eng_name", ""),
        "{{문서번호}}": over.get("number") or (p.get("doc_number_prefix", "") + doc_type if p.get("doc_number_prefix") else ""),
        "{{제정일자}}": date_clean(over.get("established", "")),
        "{{개정일자}}": date_clean(over.get("revised", over.get("established", ""))),
        "{{과제명}}": p.get("title", p.get("system", "")),
        "{{버전}}": over.get("version", ""),
        "{{작성기관}}": p.get("org", ""),
        "{{발행일자}}": fit([date_clean(over.get("issued", over.get("revised", "")))] + [r[0] for r in rev], n["{{발행일자}}"]),
        "{{작성자}}": fit(over.get("author", ppl.get("author", [])), n["{{작성자}}"]),
        "{{검토자}}": fit(over.get("reviewer", ppl.get("reviewer", [])), n["{{검토자}}"]),
        "{{승인자}}": fit(over.get("approver", ppl.get("approver", [])), n["{{승인자}}"]),
        "{{결재일자}}": fit(over.get("approval_dates", []), n["{{결재일자}}"]),
    }
    for k in list(keys):                                   # 자리 한 개짜리 목록은 글자로(기존 명세와 같은 꼴)
        if isinstance(keys[k], list) and n.get(k) == 1 and k not in ("{{작성자}}", "{{승인자}}"):
            keys[k] = keys[k][0]
    head = {"template": w["template"], "out": out_hwpx}
    for k in ("table_style", "style_para", "figure_frame", "layout", "profile"):
        if w.get(k) is not None:
            head[k] = w[k]
    cover = over.get("cover_picture") or w.get("cover_picture")
    if cover:
        head["cover_picture"] = cover
    head["keys"] = {k: keys[k] for k in KEY_ORDER}
    head["revision"] = {"title": w.get("revision_title", "제·개정 이력서"), "rows": rev or [["", "", "", ""]]}
    return head


def new_spec(facts, doc_type, template_text=None, types=None, spec_path=None, today=None, info=None, type_templates=True):
    """→ (명세 글, 채우지 못한 과제 값 목록, 기본 출력 경로). info(dict)를 주면 asks(참조할지 물어볼 관련 문서 후보)를 채운다."""
    types_dir_ok = type_templates
    types = types or json.loads((TEMPLATES / "doc_types.json").read_text(encoding="utf-8"))
    template_text = template_text if template_text is not None else (TEMPLATES / "common.md").read_text(encoding="utf-8")
    doc, over = doc_values(types, facts, doc_type)
    w = facts.get("writer") or {}
    spec_dir = (w.get("spec_dir") or "output_docs/{type}").format(type=doc_type)
    out_hwpx = over.get("out") or "%s/%s_%s.hwpx" % (spec_dir, doc_type, doc.get("name", doc_type).replace(" ", "").replace("/", ""))
    ctx = dict(facts)
    ctx["doc"] = doc
    doc["purpose"] = fill(doc.get("purpose", ""), ctx)
    head = build_head(facts, doc, over, doc_type, out_hwpx)
    tp = TEMPLATES / ("%s.md" % doc_type)
    parts = type_parts(tp.read_text(encoding="utf-8")) if (types_dir_ok and tp.is_file()) else {}
    body = render(template_text, ctx, doc, doc_type, parts)
    when = (today or datetime.date.today()).isoformat()
    top = ["# %s(%s) — 내용 명세 (deliverable-writer new_spec)" % (doc.get("name"), doc_type), "",
           "- 만든 날 %s · 과제 값 `project_facts.json` · 공통 템플릿 v1 · 문서 종류 %s. 공통부(표지·이력서·1·2장)는 과제 값 파일을 고쳐 다시 만든다." % (when, doc_type),
           "- 3장부터와 식별자 절은 '작성 필요' 자리다 — 채운 뒤 `check_spec.py` 로 검사하고 브리지 `write` 로 쓴다.", "",
           "```json", json.dumps(head, ensure_ascii=False, indent=1), "```", ""]
    text_out = "\n".join(top) + body
    left = sorted(set(VAR.findall(text_out)))
    if info is not None:
        info["asks"] = [ref_name(r) for r in ctx.get("_asks", [])]
    return text_out, left, spec_path or "%s/%s_spec.md" % (spec_dir, doc_type)


def main(argv=None):
    ap = argparse.ArgumentParser(description="공통 템플릿 + 과제 값 → 시작 명세")
    ap.add_argument("--type")
    ap.add_argument("--facts", default="project_facts.json")
    ap.add_argument("--out")
    ap.add_argument("--template", help="공통 템플릿 .md (기본: 스킬 templates/common.md)")
    ap.add_argument("--force", action="store_true", help="있는 명세를 덮는다")
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args(argv)
    types = json.loads((TEMPLATES / "doc_types.json").read_text(encoding="utf-8"))
    if a.list:
        for k, v in types["types"].items():
            print("%-4s %s (%s)" % (k, v["name"], v["eng_name"]))
        return 0
    if not a.type:
        print("--type 이 필요하다(--list 로 목록)", file=sys.stderr)
        return 2
    try:
        facts = json.loads(Path(a.facts).read_text(encoding="utf-8-sig"))
        tmpl = Path(a.template).read_text(encoding="utf-8") if a.template else None
        info = {}
        text_out, left, default_out = new_spec(facts, a.type.upper(), tmpl, types, info=info)
    except (OSError, ValueError) as e:
        print("입력 오류: %s" % e, file=sys.stderr)
        return 2
    out = Path(a.out or default_out)
    if out.exists() and not a.force:
        print("이미 있다(덮지 않음, --force 로 덮음): %s" % out, file=sys.stderr)
        return 2
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text_out, encoding="utf-8")
    needs = sum(1 for ln in text_out.split("\n") if ln.startswith("> ")) + text_out.count("| %s |" % NEED)
    print("만듦: %s · 작성 필요 %d · 채우지 못한 과제 값 %d%s" % (out, needs, len(left), (" " + ", ".join(left[:8])) if left else ""))
    if info.get("asks"):
        print("확인 필요: 참조할지 사용자에게 물을 관련 문서 %d — %s (답은 project_facts.json documents.%s.cite 에 적고 다시 만든다)" % (
            len(info["asks"]), ", ".join(info["asks"]), a.type.upper()))
    return 1 if left else 0


if __name__ == "__main__":
    sys.exit(main())
