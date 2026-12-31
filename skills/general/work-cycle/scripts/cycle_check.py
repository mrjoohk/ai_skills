#!/usr/bin/env python3
"""Read-only check before closing a unit of work: backlog, staged and unpushed work, secrets, oversized files.

Exit code: 0 nothing blocking, 1 something must be looked at, 2 could not run.
Secret values are never printed, only their location and kind.
"""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
import time

LARGE_BYTES = 50 * 2**20      # GitHub warns at 50 MB and refuses 100 MB
SCAN_BYTES = 2 * 2**20        # untracked files above this are not read for secrets
BACKLOG_FILES = 30
BACKLOG_DAYS = 3
HANDOFF_BYTES = 20 * 2**10
RULES_BYTES = 30 * 2**10
RULE_FILES = ("PROJECT_RULES.md", "GLOBAL_RULES.md", "AGENTS.md", "CLAUDE.md", "GEMINI.md")
SHOWN_STAGED = 20
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"  # what a repository without commits is compared with

SECRETS = [
    ("private key", re.compile(r"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----")),
    ("AWS access key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("GitHub token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{50,})")),
    ("API key (sk-)", re.compile(r"\bsk-[A-Za-z0-9_-]{24,}")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}")),
    ("Slack token", re.compile(r"\bxox[abeoprs]-[A-Za-z0-9-]{10,}")),
    ("quoted credential", re.compile(
        r"(?i)(?:password|passwd|secret|token|api_?key)[\"']?\s*[:=]\s*[\"'][^\"'\s<>{}$]{12,}[\"']")),
]
# Unquoted values mean a credential in settings files only; in source code they are ordinary expressions.
SETTINGS_FILES = re.compile(
    r"(?i)(?:^|/)(?:\.env[^/]*|[^/]+\.(?:env|ini|cfg|conf|toml|ya?ml|properties|sh|ps1|cmd|bat))$")
SETTINGS_SECRETS = [*SECRETS, ("unquoted credential", re.compile(
    r"(?im)^[ \t]*(?:-[ \t]+)?(?:export[ \t]+|set[ \t]+|\$env:)?[\w.-]*(?:password|passwd|secret|token|api[_-]?key|access[_-]?key)"
    r"[ \t]*[:=][ \t]*(?=\S*[0-9])(?=\S*[A-Za-z])[A-Za-z0-9_+/=.~!@%^&*-]{12,}[ \t]*(?:[#;].*)?$"))]
SECRET_NAMES = re.compile(
    r"(?i)(?:^|/)(?:\.env(?:\.(?!example$|sample$|template$)[^/]+)?|auth\.json|\.?credentials\.json|id_(?:rsa|ed25519)"
    r"|[^/]+\.(?:pem|pfx|p12))$")


class CheckError(Exception):
    pass


def git(root, *args, check=True):
    run = subprocess.run(["git", "-c", "core.quotepath=false", *args], cwd=root, capture_output=True,
                         encoding="utf-8", errors="replace", timeout=60)
    if check and run.returncode:
        raise CheckError(run.stderr.strip() or "git " + args[0] + " failed")
    return run.stdout if run.returncode == 0 else ""


def scan_text(path, text, first_line=1):
    patterns = SETTINGS_SECRETS if SETTINGS_FILES.search(path) else SECRETS
    if not any(pattern.search(text) for _, pattern in patterns):  # the usual case, much faster than line by line
        return []
    return [{"file": path, "line": number, "kind": kind}
            for number, line in enumerate(text.splitlines(), first_line)
            for kind, pattern in patterns if pattern.search(line)]


def scan_diff(diff):
    """Look only at added lines; an old secret being removed is not a new leak."""
    found, path, number, in_hunk = [], "?", 0, False
    for line in diff.split("\n"):
        if line.startswith("diff --git "):
            in_hunk = False
        elif not in_hunk and line.startswith("+++ "):
            path = line[4:].rstrip("\t\r").removeprefix("b/")
        elif line.startswith("@@"):
            number, in_hunk = int(re.search(r"\+(\d+)", line).group(1)), True
        elif in_hunk and line.startswith("+"):
            found += scan_text(path, line[1:], number)
            number += 1
        elif in_hunk and line.startswith(" "):
            number += 1
    return found


def names(output):
    return [name for name in output.split("\0") if name]


def inspect(root, mode="worktree", now=None, paths=()):
    start = root  # paths are relative to where the caller stands, as they are for git commit
    root = Path(git(root, "rev-parse", "--show-toplevel").strip())
    git_dir = Path(git(root, "rev-parse", "--absolute-git-dir").strip())
    has_head = bool(git(root, "rev-parse", "--verify", "--quiet", "HEAD", check=False))
    upstream = git(root, "rev-parse", "--abbrev-ref", "@{upstream}", check=False).strip()
    untracked = names(git(root, "ls-files", "--others", "--exclude-standard", "-z"))
    base = ["HEAD" if has_head else EMPTY_TREE]
    tracked = names(git(root, "diff", "--name-only", "-z", "--no-renames", *base))
    staged = names(git(root, "diff", "--cached", "--name-only", "-z", "--no-renames"))
    result = {"root": str(root), "mode": mode, "branch": git(root, "branch", "--show-current").strip() or "(detached)",
              "changed": len(tracked), "untracked": len(untracked), "staged": staged, "upstream": upstream or None,
              "ahead": None, "behind": None, "oldest_change_days": None,
              "secrets": [], "large": [], "blockers": [], "warnings": []}
    # Age of the changes themselves: a quiet repository edited a minute ago has no backlog.
    changed_at = [(root / name).stat().st_mtime for name in [*tracked, *untracked] if (root / name).is_file()]
    if changed_at:
        result["oldest_change_days"] = max(0, int(((now or time.time()) - min(changed_at)) // 86400))
    if upstream:
        behind, ahead = git(root, "rev-list", "--left-right", "--count", "@{upstream}...HEAD").split()
        result["ahead"], result["behind"] = int(ahead), int(behind)

    options = ["--no-color", "--no-ext-diff", "--no-renames", "-U0"]
    extra = []
    if mode == "staged":
        files = names(git(root, "diff", "--cached", "--name-only", "-z", "--no-renames", "--diff-filter=d"))
        diff = git(root, "diff", "--cached", *options)
        unstaged = len(names(git(root, "diff", "--name-only", "-z", "--no-renames")))
        if unstaged:
            result["warnings"].append(f"UNSTAGED: {unstaged} changed file(s) are not in this check; "
                                      "a commit that names paths takes them from the folder, so check it with --paths")
    elif mode == "paths":
        # git commit -- <paths> records the files as they are in the folder, whatever is staged.
        files = names(git(start, "diff", "--name-only", "-z", "--no-renames", *base, "--", *paths))
        extra = names(git(start, "ls-files", "--others", "--exclude-standard", "--full-name", "-z", "--", *paths))
        diff = git(start, "diff", *options, *base, "--", *paths)
        if not files and not extra:
            raise CheckError("Nothing to commit in the given paths")
        if extra:
            result["warnings"].append(f"NOT ADDED: {len(extra)} new file(s) in these paths; git add them first")
    elif mode == "unpushed":
        if not upstream:
            raise CheckError("No upstream branch; set one or review the commits by hand")
        # Every commit, not just the end result: a secret removed later still gets pushed.
        files = names(git(root, "log", "--format=", "--name-only", "-z", "--no-renames", "@{upstream}..HEAD"))
        diff = git(root, "log", "--format=", "-p", "-m", *options, "@{upstream}..HEAD")
    else:
        files, extra = tracked, untracked
        diff = git(root, "diff", *options, *base)
    result["secrets"] = scan_diff(diff)
    for name in dict.fromkeys([*files, *extra]):
        path = root / name
        size = path.stat().st_size if path.is_file() else 0
        if size > LARGE_BYTES:
            result["large"].append({"file": name, "mb": round(size / 2**20)})
        if SECRET_NAMES.search(name) and (size or mode == "unpushed"):
            result["secrets"].append({"file": name, "line": 0, "kind": "credential file name"})
        elif name in extra and 0 < size <= SCAN_BYTES:
            data = path.read_bytes()
            if b"\0" not in data[:8192]:
                result["secrets"] += scan_text(name, data.decode("utf-8", "replace"))

    if result["secrets"]:
        result["blockers"].append(f"SECRET: {len(result['secrets'])} possible secret(s)")
    if result["large"]:
        result["blockers"].append(f"LARGE: {len(result['large'])} file(s) over {LARGE_BYTES // 2**20} MB")
    for marker in ("MERGE_HEAD", "rebase-merge", "rebase-apply", "CHERRY_PICK_HEAD"):
        if (git_dir / marker).exists():
            result["blockers"].append("IN PROGRESS: " + marker)
    if result["behind"]:
        result["blockers"].append(f"BEHIND: upstream has {result['behind']} commit(s) not here")
    pending = result["changed"] + result["untracked"]
    if pending and (pending >= BACKLOG_FILES or (result["oldest_change_days"] or 0) >= BACKLOG_DAYS):
        result["warnings"].append(
            f"BACKLOG: {pending} uncommitted file(s), oldest changed {result['oldest_change_days'] or 0} day(s) ago")
    # The index belongs to the checkout, not the session: these may be someone else's.
    if staged and mode == "worktree":
        result["warnings"].append(f"STAGED: {len(staged)} file(s) already staged; leave out any that are not yours")
    for name in RULE_FILES:
        path = root / name
        if path.is_file() and path.stat().st_size > RULES_BYTES:
            result["warnings"].append(
                f"RULES: {name} is {path.stat().st_size // 1024} KB and read every session; split rules from history")
    handoff = root / "rd/HANDOFF.md"
    if handoff.is_file() and handoff.stat().st_size > HANDOFF_BYTES:
        result["warnings"].append(
            f"HANDOFF: rd/HANDOFF.md is {handoff.stat().st_size // 1024} KB; keep current state, move history out")
    return result


def report(result):
    ahead = "no upstream" if result["ahead"] is None else f"{result['ahead']} to push"
    print(f"{result['branch']}: {result['changed']} changed, {result['untracked']} untracked, {ahead} [{result['mode']}]")
    for line in result["blockers"]:
        print("CHECK " + line)
    for item in result["secrets"]:
        print(f"  {item['file']}:{item['line']} {item['kind']}")
    for item in result["large"]:
        print(f"  {item['file']} {item['mb']} MB")
    for line in result["warnings"]:
        print("WARN " + line)
    if result["mode"] not in ("unpushed", "paths"):
        for name in result["staged"][:SHOWN_STAGED]:
            print("  staged " + name)
        if len(result["staged"]) > SHOWN_STAGED:
            print(f"  staged ... {len(result['staged']) - SHOWN_STAGED} more (git diff --cached --name-only)")
    if not result["blockers"]:
        print("OK: nothing blocking found (pattern check, not proof)")


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument("--staged", action="store_const", dest="mode", const="staged", help="Check what will be committed")
    scope.add_argument("--paths", nargs="+", metavar="PATH", help="Check what git commit -- PATH... will record")
    scope.add_argument("--unpushed", action="store_const", dest="mode", const="unpushed", help="Check what will be pushed")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        result = inspect(args.project_root, "paths" if args.paths else args.mode or "worktree", paths=args.paths or ())
    except (CheckError, OSError, subprocess.TimeoutExpired) as exc:
        print("ERROR: " + str(exc), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2)) if args.json else report(result)
    return 1 if result["blockers"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
