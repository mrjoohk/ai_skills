#!/usr/bin/env python3
"""Progress bars from a project's roadmap file.  Reads only, unless ``--update-table`` is given.

Two layouts are recognised (``--mode auto`` takes the one the file has):

* checklist: ``### 3. Title`` headings with ``- [x]`` / ``- [ ]`` items; open items with the word 차단 count as blocked
* weighted:  a table with the columns 항목, 가중 and 진척 (percent per item)

    progress.py reports/progress/roadmap.md [--mode checklist|weighted] [--open] [--json] [--update-table]

Exit code: 0 shown, 2 the file has neither layout or cannot be read.
"""
import argparse
import json
import math
from pathlib import Path
import re
import sys
import unicodedata

WIDTH = 20
HEADING = re.compile(r"^### (\d+)\. (.+?)(?: — .*)?$")
ITEM = re.compile(r"^- \[([ xX])\] ?(.*)$")
ROW = re.compile(r"^\| *(\d+) *\|.*\| *\d+/\d+ *\|\s*$")


def percent(share):
    """Whole percent; 100 only when everything is done and 0 only when nothing is."""
    value = math.floor(share * 100 + 0.5)
    return 99 if value == 100 and share < 1 else 1 if value == 0 and share > 0 else value


def bar(share):
    cells = min(math.floor(share * WIDTH + 0.5), WIDTH if share >= 1 else WIDTH - 1)
    return f"[{'█' * cells}{'░' * (WIDTH - cells)}] {percent(share):3d}%"


def parse_checklist(text):
    stages, stage, fenced = [], None, False
    for line in text.splitlines():
        if line.startswith("```"):
            fenced = not fenced
        if fenced:
            continue
        heading, item = HEADING.match(line), ITEM.match(line)
        if heading:
            stage = {"name": f"{heading[1]}. {heading[2].strip()}", "number": int(heading[1]),
                     "done": 0, "total": 0, "blocked": 0, "open": []}
            stages.append(stage)
        elif line.startswith(("# ", "## ", "### ")):
            stage = None                        # items under other headings are not part of a stage
        elif item and stage:
            stage["total"] += 1
            if item[1] in "xX":
                stage["done"] += 1
            else:
                stage["blocked"] += "차단" in item[2]
                stage["open"].append(item[2])
    return [s for s in stages if s["total"]]


def cells(line):
    return [c.strip() for c in re.split(r"(?<!\\)\|", line.strip().strip("|"))]


def parse_weighted(text):
    items, columns = [], None
    for line in text.splitlines():
        if not line.lstrip().startswith("|"):
            columns = None
            continue
        row = cells(line)
        if {"가중", "진척"} <= set(row):
            columns = row.index("가중"), row.index("진척")
        elif columns and len(row) > max(columns):
            weight, done = (re.fullmatch(r"\**(\d+(?:\.\d+)?)\s*%?\**", row[c]) for c in columns)
            if weight and done and float(done[1]) <= 100:
                items.append({"name": row[0], "weight": float(weight[1]), "share": float(done[1]) / 100})
    return items


def label(stage):
    if stage["done"] == stage["total"]:
        return "완료"
    if stage["total"] - stage["done"] == stage["blocked"]:
        return "차단 항목만 남음"
    return "진행 중" if stage["done"] else "대기"


def pad(text, width):
    return text + " " * (width - sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in text))


def width_of(names):
    return max(sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in n) for n in names) + 2


def summarize(mode, rows):
    if mode == "checklist":
        done, total = sum(r["done"] for r in rows), sum(r["total"] for r in rows)
        blocked = sum(r["blocked"] for r in rows)
        return {"mode": mode, "share": done / total, "note": f"{done}/{total}" + (f"  (차단 {blocked})" if blocked else ""),
                "rows": [{**r, "share": r["done"] / r["total"],
                          "note": f"{r['done']}/{r['total']}  {label(r)}" + (f", 차단 {r['blocked']}" if r["blocked"] else "")}
                         for r in rows]}
    weight = sum(r["weight"] for r in rows)
    if not weight:
        raise ValueError("가중 합이 0")
    return {"mode": mode, "share": sum(r["weight"] * r["share"] for r in rows) / weight,
            "note": f"가중 평균, 항목 {len(rows)}", "rows": [{**r, "note": f"가중 {r['weight']:g}"} for r in rows]}


def short(name, limit=48):
    while width_of([name]) - 2 > limit:
        name = name.rstrip("…")[:-1] + "…"
    return name


def render(result, show_open=False):
    result = {**result, "rows": [{**r, "name": short(r["name"])} for r in result["rows"]]}
    width = width_of(["전체"] + [r["name"] for r in result["rows"]])
    lines = [f"{pad('전체', width)}{bar(result['share'])}  {result['note']}", ""]
    for r in result["rows"]:
        lines.append(f"{pad(r['name'], width)}{bar(r['share'])}  {r['note']}")
        if show_open:
            lines += [f"    - {text}" for text in r.get("open", [])]
    return "\n".join(lines)


def update_table(text, stages):
    """Refresh the last ``done/total`` cell of table rows that start with a stage number."""
    count = {s["number"]: f"{s['done']}/{s['total']}" for s in stages}
    out = []
    for line in text.split("\n"):
        row = ROW.match(line)
        if row and int(row[1]) in count:
            line = re.sub(r"\d+/\d+( *\|\s*)$", lambda m: count[int(row[1])] + m[1], line)
        out.append(line)
    return "\n".join(out)


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file", type=Path)
    ap.add_argument("--mode", choices=("auto", "checklist", "weighted"), default="auto")
    ap.add_argument("--open", action="store_true", help="also list the open items (checklist)")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--update-table", action="store_true", help="write the counts into the file's summary table (checklist)")
    a = ap.parse_args(argv)
    try:
        raw = a.file.read_bytes().decode("utf-8")
        text = raw.replace("\r\n", "\n")
        found = {"checklist": parse_checklist(text), "weighted": parse_weighted(text)}
        mode = a.mode if a.mode != "auto" else next((m for m in found if found[m]), None)
        if not mode or not found[mode]:
            raise ValueError("단계별 체크 목록이나 가중·진척 표를 찾지 못함")
        result = summarize(mode, found[mode])
        if a.update_table:
            if mode != "checklist":
                raise ValueError("--update-table은 체크 목록에만 쓴다")
            new = update_table(text, found[mode])
            if new != text:
                a.file.write_bytes((new.replace("\n", "\r\n") if "\r\n" in raw else new).encode("utf-8"))
    except (OSError, ValueError) as exc:
        print(f"progress: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=1) if a.json else render(result, a.open))
    return 0


if __name__ == "__main__":
    sys.exit(main())
