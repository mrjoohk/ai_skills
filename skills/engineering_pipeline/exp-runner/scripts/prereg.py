#!/usr/bin/env python3
"""Preregistration of an experiment: write the rules down, fix them, and refuse to run when something changed.

    prereg.py init   <file> --question "..."                  # a draft with every field to fill in
    prereg.py add    <file> --code src/a.py --data data/x.json # record SHA-256 (draft only)
    prereg.py fix    <file> --by "<the user's own words>"      # draft -> fixed; hashes are checked again
    prereg.py check  <file> [--before-run]                     # exit 1 when anything differs from what was fixed
    prereg.py deviate <file> --path src/a.py --why "..." --by "..."   # allow one changed file, visibly

Paths in the file are relative to the project root.  ``check`` also reads older files with the same layout
(``code_state.files_sha256`` and ``{"file": ..., "sha256": ...}`` anywhere).  Standard library only.
Exit code: 0 fine, 1 the check failed, 2 wrong use.
"""
import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

TODO = "TODO"
UNFIXED = ("deviations", "content_sha256")          # what may change after fixing
REQUIRED = ("question", "design", "data_rules", "experiments", "statistics", "decision_rule", "stop_rules",
            "cost_estimate", "known_limits", "outputs")


class Bad(Exception):
    """Wrong use, or a file that cannot be processed."""


def now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def template(question):
    return {
        "schema_version": "1.0.0", "kind": "preregistration", "status": "draft", "drafted": now(),
        "fixed": None, "confirmed_by": None,
        "question": question or f"{TODO}: one question this run answers",
        "design": f"{TODO}: path and section of the design or evaluation plan",
        "data_rules": {"what": f"{TODO}: sets, splits, exclusions, and whether results on them were already seen",
                       "files": []},
        "experiments": {"systems": [f"{TODO}: baseline and candidates"], "seeds": [f"{TODO}: seeds"],
                        "command": f"{TODO}: exact command"},
        "statistics": f"{TODO}: metric, unit of analysis, aggregation, uncertainty",
        "decision_rule": f"{TODO}: thresholds and what each outcome is called, including 'undecided'",
        "stop_rules": ["A run that fails for a technical reason is repeated with the same settings and recorded; "
                       "a completed run is not run again.",
                       "No rule, threshold or list in this file changes after a result has been looked at."],
        "cost_estimate": f"{TODO}: hours, GPU, disk, downloads, paid or subscription usage",
        "known_limits": [f"{TODO}: what the result will not show"],
        "outputs": [],
        "code_state": {"commit": None, "files_sha256": {}},
        "deviations": [],
    }


def load(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        raise Bad(f"no such file: {path}") from None
    except ValueError as exc:
        raise Bad(f"not JSON: {path} ({exc})") from None
    if not isinstance(data, dict):
        raise Bad(f"not a preregistration: {path}")
    return data


def save(path, data):
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def content_sha256(data):
    fixed = {k: v for k, v in data.items() if k not in UNFIXED}
    return hashlib.sha256(json.dumps(fixed, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def norm(path):
    return str(path).replace("\\", "/")


def pinned(node):
    """Every (path, sha256) the file names."""
    if isinstance(node, dict):
        if isinstance(node.get("file"), str) and isinstance(node.get("sha256"), str):
            yield norm(node["file"]), node["sha256"]
        for key, value in node.items():
            if key == "files_sha256" and isinstance(value, dict):
                yield from ((norm(p), h) for p, h in value.items() if isinstance(h, str))
            elif key != "deviations":
                yield from pinned(value)
    elif isinstance(node, list):
        for value in node:
            yield from pinned(value)


def allowed_later(data):
    """path -> hashes that recorded deviations allow."""
    out = {}
    for item in data.get("deviations") or []:
        for path, digest in ((item.get("code") or {}) if isinstance(item, dict) else {}).items():
            out.setdefault(norm(path), set()).add(digest)
    return out


def changed_files(data, root):
    later, problems = allowed_later(data), []
    for path, digest in sorted(set(pinned(data))):
        try:
            found = sha256(root / path)
        except OSError as exc:
            problems.append(f"cannot read {path} ({exc.strerror})")
            continue
        if found != digest and found not in later.get(path, ()):
            problems.append(f"changed: {path}")
    return problems


def unfinished(data):
    def walk(node, where):
        if isinstance(node, dict):
            for key, value in node.items():
                yield from walk(value, f"{where}.{key}" if where else key)
        elif isinstance(node, list):
            for i, value in enumerate(node):
                yield from walk(value, f"{where}[{i}]")
        elif isinstance(node, str) and re.match(TODO + r"\b", node):
            yield f"not filled in: {where}"
    problems = list(walk(data, ""))
    problems += [f"missing: {key}" for key in REQUIRED if not data.get(key)]
    if not any(True for _ in pinned(data)):
        problems.append("no code or data hash recorded (prereg.py add)")
    return problems


def existing_outputs(data, root):
    out = []
    for path in data.get("outputs") or []:
        target = root / path
        if target.is_file() or (target.is_dir() and any(target.iterdir())):
            out.append(f"output already exists: {norm(path)}")
    return out


def git_commit(root):
    def git(*args):
        run = subprocess.run(["git", *args], cwd=root, capture_output=True, encoding="utf-8", errors="replace")
        return run.stdout.strip() if run.returncode == 0 else None
    try:
        head = git("rev-parse", "HEAD")
        return head and head + (" plus uncommitted working tree" if git("status", "--porcelain") else "")
    except OSError:
        return None


def relative(path, root):
    path = Path(path)
    full = (path if path.is_absolute() else root / path).resolve()
    if not full.is_file():
        raise Bad(f"no such file: {path}")
    try:
        return norm(full.relative_to(root.resolve()))
    except ValueError:
        return norm(full)                       # data kept outside the project


def need_draft(data):
    if data.get("status") != "draft":
        raise Bad("already fixed: write a new preregistration, or record a deviation")


def report(problems, fine):
    for line in problems:
        print("FAIL " + line)
    if not problems:
        print(fine)
    return 1 if problems else 0


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def command(name, **kw):
        p = sub.add_parser(name, **kw)
        p.add_argument("file", type=Path)
        p.add_argument("--project-root", type=Path, default=Path(os.environ.get("AI_PROJECT_ROOT") or "."))
        return p

    command("init").add_argument("--question")
    p = command("add")
    p.add_argument("--code", nargs="+", default=[])
    p.add_argument("--data", nargs="+", default=[])
    p.add_argument("--output", nargs="+", default=[], help="files or folders the run will create")
    command("fix").add_argument("--by", required=True, help="who approved, in their own words")
    command("check").add_argument("--before-run", action="store_true", help="also fail when an output already exists")
    p = command("deviate")
    p.add_argument("--path", required=True)
    p.add_argument("--why", required=True)
    p.add_argument("--by", required=True)
    a = ap.parse_args(argv)
    root = a.project_root

    try:
        if a.cmd == "init":
            if a.file.exists():
                raise Bad(f"already there: {a.file}")
            a.file.parent.mkdir(parents=True, exist_ok=True)
            save(a.file, template(a.question))
            print(f"draft: {a.file}")
            return 0
        data = load(a.file)
        if a.cmd == "add":
            need_draft(data)
            hashes = data.setdefault("code_state", {}).setdefault("files_sha256", {})
            for path in a.code:
                rel = relative(path, root)
                hashes[rel] = sha256(root / rel)
            files = data.setdefault("data_rules", {}).setdefault("files", [])
            for path in a.data:
                rel = relative(path, root)
                files[:] = [x for x in files if x.get("file") != rel] + [{"file": rel, "sha256": sha256(root / rel)}]
            data["outputs"] = list(dict.fromkeys((data.get("outputs") or []) + [norm(x) for x in a.output]))
            save(a.file, data)
            print(f"{len(hashes)} code file(s), {len(files)} data file(s), {len(data['outputs'])} output(s)")
            return 0
        if a.cmd == "fix":
            need_draft(data)
            if not a.by.strip():
                raise Bad("--by is empty")
            problems = unfinished(data) + changed_files(data, root) + existing_outputs(data, root)
            if not problems:
                data.update(status="fixed", fixed=now(), confirmed_by=a.by)
                data.setdefault("code_state", {})["commit"] = git_commit(root)
                data["content_sha256"] = content_sha256(data)
                save(a.file, data)
            return report(problems, f"fixed: {a.file}")
        if a.cmd == "deviate":
            if data.get("status") != "fixed":
                raise Bad("not fixed yet: change the draft instead")
            rel = relative(a.path, root)
            if rel not in {p for p, _ in pinned(data)}:
                raise Bad(f"not named in the preregistration: {rel}")
            data.setdefault("deviations", []).append(
                {"date": now(), "why": a.why, "confirmed_by": a.by, "code": {rel: sha256(root / rel)}})
            save(a.file, data)
            print(f"deviation {len(data['deviations'])} recorded: {rel}")
            return 0
        problems = [] if data.get("status") == "fixed" else [f"not fixed (status: {data.get('status')})"]
        if not data.get("content_sha256"):
            print("WARN no content_sha256: a later edit of the rules cannot be seen here (older file?)")
        elif data["content_sha256"] != content_sha256(data):
            problems.append("the text was edited after it was fixed")
        problems += changed_files(data, root)
        if a.before_run:
            problems += existing_outputs(data, root)
        count = len({p for p, _ in pinned(data)})
        if not count:
            problems.append("no file hash found in a known layout: nothing was compared")
        return report(problems, f"OK: fixed, {count} file(s) unchanged, {len(data.get('deviations') or [])} deviation(s)")
    except (Bad, OSError) as exc:
        print(f"prereg: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
