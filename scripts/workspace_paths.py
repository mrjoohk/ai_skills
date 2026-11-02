#!/usr/bin/env python3
"""Resolve shared skills without a machine-specific workspace path."""
import argparse
import json
import os
from pathlib import Path
import sys


def library_at(path):
    path = Path(path).expanduser().resolve()
    manifest = path / "skills/pipelines.json"
    if not manifest.is_file():
        return None
    catalog = json.loads(manifest.read_text(encoding="utf-8"))
    if not isinstance(catalog.get("categories"), dict):
        raise ValueError("Invalid skill catalog: " + str(manifest))
    return path


def find_library(start=None, environ=None):
    environ = os.environ if environ is None else environ
    override = environ.get("AI_SKILLS_HOME")
    if override:
        path = Path(override).expanduser()
        if not path.is_absolute():
            raise ValueError("AI_SKILLS_HOME must be an absolute ai_skills repository path")
        found = library_at(path)
        if found is None:
            raise ValueError("AI_SKILLS_HOME has no skills/pipelines.json: " + str(path))
        return found
    start = Path(start or Path.cwd()).resolve()
    if start.is_file():
        start = start.parent
    for parent in (start, *start.parents):
        candidate = parent if parent.name == "ai_skills" else parent / "ai_skills"
        found = library_at(candidate)
        if found is not None:
            return found
    raise ValueError("Shared skills not found; keep ai_skills beside the projects or set AI_SKILLS_HOME")


def find_project(start=None, environ=None):
    environ = os.environ if environ is None else environ
    override = environ.get("AI_PROJECT_ROOT")
    if override:
        root = Path(override).expanduser()
        if not root.is_absolute() or not root.is_dir():
            raise ValueError("AI_PROJECT_ROOT must be an existing absolute project directory")
        return root.resolve()
    start = Path(start or Path.cwd()).resolve()
    if start.is_file():
        start = start.parent
    fallback = None
    for parent in (start, *start.parents):
        if (parent / "ai_skills/skills/pipelines.json").is_file():
            break  # Workspace-wide instructions do not define a working project.
        if (parent / ".git").exists():
            return parent
        if fallback is None and any((parent / marker).is_file() for marker in ("PROJECT_RULES.md", "AGENTS.md")):
            fallback = parent
    return fallback or start


def skill_path(library, name):
    library = Path(library).resolve()
    catalog = json.loads((library / "skills/pipelines.json").read_text(encoding="utf-8"))
    matches = []
    for category, names in catalog["categories"].items():
        if name in names:
            path = (library / "skills" / category / name).resolve()
            if not path.is_relative_to(library / "skills") or not (path / "SKILL.md").is_file():
                raise ValueError("Invalid or missing skill: " + name)
            matches.append(path)
    if len(matches) != 1:
        raise ValueError("Unknown or ambiguous skill: " + name)
    return matches[0]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", type=Path, default=Path.cwd())
    parser.add_argument("--project-root", type=Path)
    parser.add_argument("--skill", help="Resolve one canonical skill by catalog name")
    args = parser.parse_args(argv)
    try:
        library = find_library(args.start)
        project = (args.project_root.resolve() if args.project_root else find_project(args.start))
        if not project.is_dir():
            raise ValueError("Project root is not a directory: " + str(project))
        result = {"workspace_root": str(library.parent), "skills_home": str(library),
                  "catalog": str(library / "skills/pipelines.json"), "project_root": str(project)}
        rules = library.parent / "GLOBAL_RULES.md"
        result["global_rules"] = str(rules) if rules.is_file() else None
        if args.skill:
            result["skill_dir"] = str(skill_path(library, args.skill))
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, KeyError) as exc:
        print("ERROR: " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
