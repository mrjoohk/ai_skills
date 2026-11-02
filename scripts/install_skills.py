#!/usr/bin/env python3
"""Install grouped skills and their declared project tools."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import re
import shutil
import stat
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent
LIBRARY = ROOT / "skills"


def load_catalog():
    catalog = json.loads((LIBRARY / "pipelines.json").read_text(encoding="utf-8"))
    paths = {}
    for category, names in catalog["categories"].items():
        if not re.fullmatch(r"[a-z0-9_]+", category):
            raise ValueError("Invalid category: " + category)
        for name in names:
            if not re.fullmatch(r"[a-z0-9-]+", name) or name in paths:
                raise ValueError("Invalid or duplicate skill: " + name)
            folder = LIBRARY / category / name
            if not (folder / "SKILL.md").is_file():
                raise ValueError("Missing skill: " + str(folder))
            for relative in catalog.get("skill_required_files", {}).get(name, []):
                source = (folder / relative).resolve()
                if not source.is_relative_to(folder.resolve()) or not source.is_file():
                    raise ValueError("Missing or invalid required skill resource: " + str(source))
            paths[name] = folder
    return catalog, paths


TARGET_FOLDERS = {"claude": ".claude", "codex": ".agents"}


def target_directories(project, target):
    runtimes = tuple(TARGET_FOLDERS) if target == "both" else (target,)
    destinations = [project / TARGET_FOLDERS[runtime] / "skills" for runtime in runtimes]
    for destination in destinations:
        if not destination.resolve().is_relative_to(project):
            raise ValueError("Installation directory resolves outside the requested root")
        if destination.resolve().is_relative_to(LIBRARY.resolve()):
            raise ValueError("Installation directory overlaps canonical skills")
    return destinations


def is_directory_link(path):
    """Recognize POSIX/Windows symlinks and Windows directory junctions."""
    if path.is_symlink():
        return True
    try:
        return getattr(path.lstat(), "st_reparse_tag", None) == getattr(stat, "IO_REPARSE_TAG_MOUNT_POINT", 0xA0000003)
    except FileNotFoundError:
        return False


def create_directory_link(source, target):
    """Prefer a symlink; Windows junctions also work without developer mode."""
    try:
        target.symlink_to(source, target_is_directory=True)
    except OSError as exc:
        if os.name != "nt" or getattr(exc, "winerror", None) != 1314:
            raise
        # Values are literal PowerShell strings. Never interpret paths as code.
        quoted = ["'" + str(p).replace("'", "''") + "'" for p in (target, source)]
        script = "$ErrorActionPreference = 'Stop'\nNew-Item -ItemType Junction -Path {} -Target {} | Out-Null".format(*quoted)
        command = base64.b64encode(script.encode("utf-16le")).decode("ascii")
        subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand", command],
                       check=True, capture_output=True, text=True)


def install_links(catalog, paths, selected, root, target, *, check=False, dry_run=False):
    """Preflight the whole selection and never replace an existing skill folder."""
    destinations = target_directories(root, target)
    pending, conflicts = [], []
    for destination in destinations:
        for parent in [destination, *destination.parents]:
            if parent.exists() and not parent.is_dir():
                raise ValueError("Directory target is a file: " + str(parent))
            if parent == root:
                break
        for name in selected:
            source = paths[name].resolve()
            if not source.is_relative_to(LIBRARY.resolve()) or not (source / "SKILL.md").is_file():
                raise ValueError("Link source resolves outside canonical skills or is missing: " + str(source))
            for resource in source.rglob("*"):
                if not resource.resolve().is_relative_to(LIBRARY.resolve()):
                    raise ValueError("Linked skill resource resolves outside canonical skills: " + str(resource))
            entry = destination / name
            if os.path.lexists(entry):
                if is_directory_link(entry) and entry.resolve() == source:
                    continue
                conflicts.append(entry)
            else:
                pending.append((source, entry))
        for old, alias in catalog.get("skill_aliases", {}).items():
            if alias["skill"] in selected and os.path.lexists(destination / old / "SKILL.md"):
                conflicts.append(destination / old)
    if conflicts:
        print("Existing skill copies or other links were preserved; no links written. Review and archive them before linking:",
              file=sys.stderr)
        for entry in conflicts:
            print(entry, file=sys.stderr)
        return 1
    print(f"skills={len(selected)} links_to_create={len(pending)} target={target}")
    if check:
        if pending:
            print("Shared skill links are missing.", file=sys.stderr)
            return 1
        print("Shared skill links match canonical sources.")
        return 0
    if dry_run:
        return 0
    created = []
    try:
        for source, entry in pending:
            entry.parent.mkdir(parents=True, exist_ok=True)
            create_directory_link(source, entry)
            created.append(entry)
    except (OSError, subprocess.CalledProcessError):
        # Remove only links created by this invocation, never their targets.
        for entry in reversed(created):
            if entry.is_symlink():
                entry.unlink()
            elif is_directory_link(entry):
                entry.rmdir()
        raise
    print("Linked canonical skills. No project tools or skill copies were installed.")
    return 0


def build_payload(catalog, paths, selected, project, target="claude", include_tools=True):
    destinations = target_directories(project, target)
    payload = []
    excludes = catalog.get("skill_install_excludes", {})
    for destination in destinations:
        for name in selected:
            for source in sorted(paths[name].rglob("*")):
                if not source.is_file() or "__pycache__" in source.parts or source.suffix == ".pyc":
                    continue
                relative = source.relative_to(paths[name])
                if any(relative == Path(prefix) or Path(prefix) in relative.parents for prefix in excludes.get(name, [])):
                    continue
                payload.append((source, destination / name / relative, destination))

    if include_tools:
        for resource in catalog.get("project_resources", []):
            if not set(resource["when_skills"]) & set(selected):
                continue
            source_root = (ROOT / resource["source"]).resolve()
            relative = Path(resource["destination"])
            if (not source_root.is_relative_to(LIBRARY.resolve()) or not source_root.is_dir()
                    or relative.is_absolute() or PureWindowsPath(resource["destination"]).drive
                    or ".." in relative.parts or not relative.parts or relative.parts[0] not in {"tools", "document_templates"}):
                raise ValueError("Invalid project resource: " + str(resource))
            target_root = project / relative
            for required in resource.get("required_files", []):
                source = (source_root / required).resolve()
                if not source.is_relative_to(source_root) or not source.is_file():
                    raise ValueError("Missing or invalid required project resource: " + str(source))
            for source in sorted(source_root.rglob("*")):
                if source.is_file() and "__pycache__" not in source.parts and source.suffix != ".pyc":
                    payload.append((source, target_root / source.relative_to(source_root), target_root))

    return payload


def main(argv=None):
    catalog, paths = load_catalog()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path)
    parser.add_argument("--scope", choices=["project", "user"], default="project",
                        help="Install for one project (default) or this user's runtimes")
    parser.add_argument("--user-home", type=Path,
                        help="User home override for isolated setup or testing; requires --scope user")
    parser.add_argument("--mode", choices=["copy", "link"], default="copy",
                        help="Copy a snapshot (default) or link skill directories to canonical sources")
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--pipeline", choices=["all", *catalog["pipelines"]])
    selection.add_argument("--category", action="append", choices=list(catalog["categories"]),
                           help="Select canonical categories; may be repeated")
    parser.add_argument("--include-skill", action="append", default=[], choices=sorted(paths),
                        help="Include shared dependencies beyond the selected pipeline/categories")
    parser.add_argument("--target", choices=["claude", "codex", "both"], default="claude")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--check", action="store_true", help="Verify expected files without creating or changing anything")
    parser.add_argument("--overwrite", action="store_true", help="Replace differing files; preserve extra project files")
    parser.add_argument("--migrate-legacy", action="store_true", help="Archive unchanged retired SKILL.md entrypoints; preserve other legacy files")
    parser.add_argument("--without-project-tools", action="store_true", help="Skip tools/ and document_templates/ deployment; keep skill resources")
    args = parser.parse_args(argv)
    if args.scope == "project" and args.project_root is None:
        parser.error("--project-root is required for --scope project")
    if args.scope == "project" and args.user_home is not None:
        parser.error("--user-home requires --scope user")
    if args.scope == "user" and args.project_root is not None:
        parser.error("--project-root cannot be combined with --scope user")
    if args.mode == "link" and (args.overwrite or args.migrate_legacy):
        parser.error("Link mode preserves existing copies; --overwrite and --migrate-legacy are unsupported")
    if args.check and args.overwrite:
        parser.error("--check cannot be combined with --overwrite")
    if args.category:
        selected = list(dict.fromkeys(name for category in args.category for name in catalog["categories"][category]))
    else:
        selected = sorted(paths) if args.pipeline in (None, "all") else catalog["pipelines"][args.pipeline]["skills"]
        if len(selected) != len(set(selected)) or any(name not in paths for name in selected):
            parser.error("Pipeline contains duplicate or unknown skills")
    selected = list(dict.fromkeys([*selected, *args.include_skill]))
    project = (args.project_root if args.scope == "project" else args.user_home or Path.home()).resolve()
    if args.mode == "link":
        try:
            return install_links(catalog, paths, selected, project, args.target, check=args.check, dry_run=args.dry_run)
        except (ValueError, OSError, subprocess.CalledProcessError) as exc:
            parser.error(str(exc))
    try:
        destinations = target_directories(project, args.target)
        payload = build_payload(catalog, paths, selected, project, args.target,
                                args.scope == "project" and not args.without_project_tools)
    except ValueError as exc:
        parser.error(str(exc))
    pending, conflicts, targets = [], [], set()
    for source, target, boundary in payload:
        if not source.resolve().is_relative_to(LIBRARY.resolve()):
            parser.error("Source resolves outside canonical skills: " + str(source))
        resolved = target.resolve()
        if target in targets:
            parser.error("Duplicate deployment target: " + str(target))
        targets.add(target)
        for parent in target.parents:
            if parent.exists() and not parent.is_dir():
                parser.error("Directory target is a file: " + str(parent))
            if parent == project:
                break
        if not resolved.is_relative_to(project) or not resolved.is_relative_to(boundary.resolve()):
            parser.error("Linked path escapes installation directory: " + str(target))
        if resolved.is_relative_to(LIBRARY.resolve()):
            parser.error("Linked path overlaps canonical skills: " + str(target))
        if target.exists():
            if not target.is_file():
                parser.error("File target is a directory: " + str(target))
            if source.read_bytes() == target.read_bytes():
                continue
            if not args.overwrite:
                conflicts.append(target)
        pending.append((source, target))

    retired = []
    for destination in destinations:
        for old, alias in catalog.get("skill_aliases", {}).items():
            if alias["skill"] not in selected:
                continue
            entry = destination / old / "SKILL.md"
            if not entry.exists():
                continue
            if not entry.resolve().is_relative_to(destination.resolve()) or not entry.is_file():
                parser.error("Invalid legacy entrypoint: " + str(entry))
            try:
                old_text = entry.read_text(encoding="utf-8-sig")
            except UnicodeError:
                parser.error("Legacy entrypoint is not UTF-8; manual review required: " + str(entry))
            digest = hashlib.sha256(old_text.replace("\r\n", "\n").encode("utf-8")).hexdigest()
            if digest != catalog.get("retired_entrypoint_hashes", {}).get(old):
                parser.error("Customized retired skill requires manual review; no files written: " + str(entry))
            if not args.migrate_legacy:
                parser.error("Retired entrypoint would duplicate the merged skill. Use --migrate-legacy after review: " + str(entry))
            target = destination.parent / "retired-skills" / old / ("SKILL." + digest[:12] + ".md")
            if (not target.resolve().is_relative_to(project)
                    or target.resolve().is_relative_to(LIBRARY.resolve()) or target.exists()):
                parser.error("Invalid or existing legacy archive: " + str(target))
            for parent in target.parents:
                if parent.exists() and not parent.is_dir():
                    parser.error("Legacy archive parent is a file: " + str(parent))
                if parent == project:
                    break
            retired.append((entry, target))

    if conflicts:
        print("Existing files differ; no files written. Review before using --overwrite:", file=sys.stderr)
        for target in conflicts:
            print(target, file=sys.stderr)
        return 1
    label = ",".join(args.category) if args.category else args.pipeline or "all"
    print(f"selection={label} skills={len(selected)} files_to_copy={len(pending)} retired_entrypoints={len(retired)} target={args.target}")
    if args.check:
        if pending or retired:
            print("Installation is missing or differs from canonical sources.", file=sys.stderr)
            return 1
        print("Installation matches canonical sources.")
        return 0
    if args.dry_run:
        return 0
    for source, target in pending:
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    for source, target in retired:
        target.parent.mkdir(parents=True, exist_ok=True)
        source.rename(target)
    print("Installed. Canonical sources remain in skills/; extra project files were preserved.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
