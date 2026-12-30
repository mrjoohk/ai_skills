#!/usr/bin/env python3
"""Create a new project from templates/project: entry points, folders and, on request, tracking tools.

Never overwrites a file, never runs git. Existing files are reported as kept.
"""
import argparse
from pathlib import Path
import sys

TEMPLATE = Path(__file__).resolve().parents[1] / "templates/project"
# template file -> project file
CORE = {
    "AGENTS.md": "AGENTS.md",
    "CLAUDE.md": "CLAUDE.md",
    "PROJECT_RULES.template.md": "PROJECT_RULES.md",
    "gitignore.template": ".gitignore",
    "rd/HANDOFF.template.md": "rd/HANDOFF.md",
}
STANDALONE = {"GLOBAL_RULES.md": "GLOBAL_RULES.md"}
TRACKED = ("graph", "logs", "policies", "tools")
NAME = "<프로젝트명>"


def plan(tracked=False, standalone=False):
    files = {**CORE, **(STANDALONE if standalone else {})}
    for folder in TRACKED if tracked else ():
        for path in sorted((TEMPLATE / folder).rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts:
                name = path.relative_to(TEMPLATE).as_posix()
                files[name] = name
    # Folders are the ones the template holds open with .gitkeep.
    for path in sorted(TEMPLATE.rglob(".gitkeep")):
        name = path.relative_to(TEMPLATE).as_posix()
        files[name] = name
    return files


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, required=True)
    parser.add_argument("--name", help="Project name; default: the folder name")
    parser.add_argument("--tracked", action="store_true", help="Add logs, ledger and their tools")
    parser.add_argument("--standalone", action="store_true", help="Add GLOBAL_RULES.md for use without the shared library")
    parser.add_argument("--merge", action="store_true", help="Allow a folder that is not empty; adds only missing files")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    root = args.project_root.resolve()
    name = args.name or root.name
    try:
        if root.is_relative_to(TEMPLATE.parents[1]):
            raise ValueError("Project must be outside the ai_skills library: " + str(root))
        if root.exists() and any(root.iterdir()) and not args.merge:
            raise ValueError("Folder is not empty; use --merge to add only missing files: " + str(root))
        created = kept = 0
        for source, target_name in plan(args.tracked, args.standalone).items():
            target = root / target_name
            # A folder that already has content needs no placeholder.
            if target.exists() or (target.name == ".gitkeep" and target.parent.is_dir() and any(target.parent.iterdir())):
                kept += 1
                if target.name != ".gitkeep":
                    print("KEEP   " + target_name)
                continue
            created += 1
            print("CREATE " + target_name)
            if not args.dry_run:
                target.parent.mkdir(parents=True, exist_ok=True)
                data = (TEMPLATE / source).read_bytes()
                if source in CORE:
                    data = data.decode("utf-8").replace(NAME, name).encode("utf-8")
                with target.open("xb") as stream:
                    stream.write(data)
        print(f"{'Would create' if args.dry_run else 'Created'} {created}, kept {kept}: {root}")
        return 0
    except (OSError, ValueError) as exc:
        print("ERROR: " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
