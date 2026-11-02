#!/usr/bin/env python3
"""ICD 내용 명세의 그림 줄 크기 표기("가로x세로" mm)를 그림 보고(icd_render_report.json)와 맞춘다 — icd-writer 스킬 runtime.

사용(작업 프로젝트 루트에서 — java·한/글 없이 돈다):
  python <skills>/icd-writer/runtime/icd_spec_sizes.py <명세.md> <icd_render_report.json> [--write]
명세의 그림 줄 '![캡션](<경로>/<그림 이름>.png "가로x세로")' 가운데 파일 이름이 보고의 그림(<그림 이름>.puml)과 같은 줄의 크기 표기를
보고 size_mm 과 대조한다. --write 면 다른 표기(없으면 더한다)를 고쳐 쓴다 — 다른 글자·줄 끝·BOM 은 그대로.
알리는 것(끝 코드 1):
  크기 표기가 보고와 다르다(--write 로 고친다) · 보고에 없는 그림(.puml 이 없거나 그리지 않았다) · 위반이 있는 그림을 넣었다 ·
  보고의 그림을 명세에 넣지 않았다 · 그림 파일이 보고의 그림 폴더(out)와 다른 폴더다 · 그림 파일이 없다 · 보고가 초안(--draft)·
  환경 문제로 끝난 보고다.
견본 검사(--templates) 보고는 참고로만 적는다(템플릿 명세 검사용).
끝 코드: 0 맞음(--write 로 고친 뒤 남은 것이 없음 포함) · 1 고칠 것이 남았다 · 2 사용법·파일 오류.
"""
import argparse
import json
import re
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

# doc-writer write_doc.FIG_RX·office-drm-bridge FIG_LINE 과 같은 꼴(줄 전체가 그림 줄)
FIG_LINE = re.compile(r'^(!\[[^\]]*\]\(([^)"]*?))(?:\s+"(\d+(?:\.\d+)?)x(\d+(?:\.\d+)?)")?\)\s*$')
KIND_RX = re.compile(r"_(CTX|NET|SEQ|STATE)(?:_(?:EXT|INT))?(?:_\d+)?$")   # ICD 그림 이름 끝(icd_render_check.KIND_RX — PKT 는 없앴다)


def mm_text(x):
    """icd_render_check.mm_text 와 같다 — 소수 한 자리, 끝 0 은 뺀다(150.0 → '150')."""
    return ("%.1f" % x).rstrip("0").rstrip(".")


def tail(p, n=3):
    """경로 끝 n 칸(/ 와 \\ 를 모두 나눔) — Windows 워커 보고의 out 과 이 세션의 명세 경로를 견준다."""
    return [x for x in re.split(r"[\\/]+", str(p)) if x][-n:]


def find_file(spec, rel):
    """명세의 그림 경로(저장소 기준 상대 경로)가 가리키는 파일 — 명세 폴더와 그 위 폴더들에서 찾는다."""
    rp = Path(rel)
    if rp.is_absolute():
        return rp if rp.is_file() else None
    for base in [Path.cwd()] + list(spec.resolve().parents):
        if (base / rp).is_file():
            return base / rp
    return None


def check(spec, rep, write=False):
    """→ (새 글 또는 None, 고칠 것 목록, 참고 목록, 고친 줄 수)."""
    raw = spec.read_bytes()
    bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig")
    figs = rep.get("figures") or {}
    issues, notes, seen, changed = [], [], set(), 0
    if rep.get("tool") != "icd_render_check":
        raise ValueError("icd_render_check 보고가 아니다")
    if rep.get("draft") or (rep.get("summary") or {}).get("draft"):
        issues.append("보고가 초안(--draft — 제출용 환경이 아니다)이다: 크기가 Windows 제출용 그림과 다를 수 있다")
    if rep.get("problems"):
        issues.append("보고에 문제(%s)가 있다 — 그림을 다시 그린다" % ", ".join(sorted({p[0] for p in rep["problems"]})))
    if rep.get("templates"):
        notes.append("견본 검사(--templates) 보고다 — 템플릿 명세만 이 보고로 맞춘다")
    out_tail = tail(rep.get("out", ""))
    lines = re.findall(r"[^\n]*\n|[^\n]+\Z", text)        # \n 으로만 나눈다(str.splitlines 는 \x0b·\x85·\u2028 등에서도 나눈다)
    fence = None                                              # 코드 울타리(``` 또는 ~~~) 안은 그림 줄로 보지 않는다
    for i, ln in enumerate(lines):
        body = ln.rstrip("\r\n")
        st = body.lstrip()
        if fence is None and st.startswith(("```", "~~~")):
            fence = st[:3]
            continue
        if fence is not None:
            if st.startswith(fence):
                fence = None
            continue
        m = FIG_LINE.match(body)
        if not m:
            continue
        path = m.group(2).strip()
        name = re.split(r"[\\/]", path)[-1]
        if not name.lower().endswith(".png"):
            continue
        stem = name[:-4]
        key = stem + ".puml"
        where = "%d행 %s" % (i + 1, name)
        if key not in figs:
            if KIND_RX.search(stem):
                issues.append("%s: 보고에 없는 ICD 그림이다(uml 폴더에 %s 가 없거나 다른 폴더의 보고)" % (where, key))
            else:
                notes.append("%s: ICD 그림 이름이 아니다 — 크기 표기를 보지 않는다" % where)
            continue
        seen.add(key)
        r = figs[key]
        if r.get("lint"):
            issues.append("%s: 위반이 있는 그림이다(%s) — 고친 뒤 다시 그린다" % (where, ", ".join(sorted({x[0] for x in r["lint"]}))))
        size = r.get("size_mm")
        if not size:
            issues.append("%s: 보고에 크기가 없다(그리지 않은 그림)" % where)
            continue
        f = find_file(spec, path)
        if f is None:
            issues.append("%s: 그림 파일이 없다: %s" % (where, path))
        elif out_tail and tail(f.parent) != out_tail:
            issues.append("%s: 그림 폴더(%s)가 보고의 그림 폴더(…/%s)와 다르다" % (where, "/".join(tail(f.parent)), "/".join(out_tail)))
        want = "%sx%s" % (mm_text(size[0]), mm_text(size[1]))
        have = "%sx%s" % (m.group(3), m.group(4)) if m.group(3) else None
        if have is not None and have == want:
            continue
        if write:
            end = ln[len(body):]
            lines[i] = '%s "%s")%s' % (m.group(1).rstrip(), want, end)
            changed += 1
            notes.append("%s: 크기 표기 %s → %s" % (where, have or "(없음)", want))
        else:
            issues.append("%s: 크기 표기 %s → 보고 %s (--write 로 고친다)" % (where, have or "(없음)", want))
    for key in sorted(set(figs) - seen):
        if not figs[key].get("lint") and figs[key].get("size_mm"):
            issues.append("보고의 그림 %s 를 명세에 넣지 않았다" % key[:-5])
    new = None
    if changed:
        new = ("﻿" if bom else "") + "".join(lines)
    return new, issues, notes, changed


def main(argv=None):
    ap = argparse.ArgumentParser(description="ICD 명세 그림 크기 표기 맞추기")
    ap.add_argument("spec")
    ap.add_argument("report")
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args(argv)
    spec, rp = Path(a.spec), Path(a.report)
    try:
        rep = json.loads(rp.read_text(encoding="utf-8-sig"))
        new, issues, notes, changed = check(spec, rep, a.write)
    except (OSError, ValueError, UnicodeDecodeError) as e:
        print("읽지 못했다: %s" % e)
        return 2
    if new is not None:
        spec.write_bytes(new.encode("utf-8"))
    for n in notes:
        print("  참고 %s" % n)
    for x in issues:
        print("  고칠 것 %s" % x)
    print("icd_spec_sizes — %s · 고친 줄 %d · 고칠 것 %d" % ("OK" if not issues else "FAIL", changed, len(issues)))
    return 0 if not issues else 1


if __name__ == "__main__":
    sys.exit(main())
