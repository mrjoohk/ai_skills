#!/usr/bin/env python3
"""Build/check a shared-skill starter or explicit per-project skill snapshots."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import sys

import install_skills as installer

MANIFEST = "skills-manifest.json"
TEXT_SUFFIXES = {".md", ".py", ".json", ".yaml", ".yml", ".txt", ".csv", ".sh", ".ps1", ".html", ".css", ".js"}


def digest(path):
    data = path.read_bytes()
    if path.suffix.lower() in TEXT_SUFFIXES:
        text = data.decode("utf-8-sig")
        data = text.replace("\r\n", "\n").replace("\r", "\n").encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def relative_name(relative):
    """Accept one portable spelling; never silently normalize manifest input."""
    if not isinstance(relative, str) or not relative:
        raise ValueError("Generated path must be a nonempty string")
    name = PurePosixPath(relative)
    if (name.is_absolute() or ".." in name.parts or relative != name.as_posix()
            or "\\" in relative or ":" in relative
            or any(ord(char) < 32 for char in relative)
            or any(part.endswith((".", " ")) for part in name.parts)
            or any(re.match(r"(?i)^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\.|$)", part)
                   for part in name.parts)):
        raise ValueError("Invalid generated path: " + relative)
    return name


def path_key(path):
    """Compare resolved targets using this platform's filesystem case rules."""
    return os.path.normcase(str(path.resolve()))


def owned_path(project, relative):
    name = relative_name(relative)
    if len(name.parts) < 4 or name.parts[:2] not in {
            (".claude", "skills"), (".agents", "skills")}:
        raise ValueError("Invalid generated path: " + relative)
    target = project.joinpath(*name.parts)
    boundary = project / name.parts[0] / "skills"
    if (target.is_symlink() or not target.resolve().is_relative_to(project)
            or not target.resolve().is_relative_to(boundary.resolve())
            or target.resolve().is_relative_to(installer.LIBRARY.resolve())):
        raise ValueError("Generated path escapes its deployment root: " + relative)
    for parent in target.parents:
        if parent.exists() and not parent.is_dir():
            raise ValueError("Generated parent is a file: " + str(parent))
        if parent == project:
            break
    return target


def previous_entries(project, old, generated_by):
    """Validate all ownership claims before any copy, prune, or manifest write."""
    if not isinstance(old, dict):
        raise ValueError("Invalid manifest structure")
    if not old:
        return {}
    if (type(old.get("schema_version")) is not int or old["schema_version"] != 1
            or old.get("generated_by") != generated_by):
        raise ValueError("Unrecognized manifest; preserve it and review manually")
    if not isinstance(old.get("files"), list):
        raise ValueError("Invalid manifest file list")
    previous = {}
    for entry in old["files"]:
        if (not isinstance(entry, dict)
                or not isinstance(entry.get("sha256"), str)
                or not re.fullmatch(r"[0-9a-f]{64}", entry["sha256"])):
            raise ValueError("Invalid manifest file entry or SHA-256")
        target = owned_path(project, entry.get("path"))
        source = relative_name(entry.get("source"))
        if len(source.parts) < 4 or source.parts[0] != "skills":
            raise ValueError("Invalid manifest source path: " + entry["source"])
        key = path_key(target)
        if key in previous:
            raise ValueError("Duplicate previous manifest target: " + entry["path"])
        previous[key] = entry
    return previous


def expected(project, mode=None):
    catalog, paths = installer.load_catalog()
    profile = catalog["project_template"]
    mode = mode or profile.get("mode", "snapshot")
    if mode not in {"shared", "snapshot"}:
        raise ValueError("Unknown project template mode: " + str(mode))
    selected = list(dict.fromkeys(
        [name for category in profile["categories"] for name in catalog["categories"][category]]
        + profile.get("include_skills", [])))
    if any(name not in paths for name in selected):
        raise ValueError("Unknown template dependency")
    payload = (installer.build_payload(catalog, paths, selected, project, "both", include_tools=False)
               if mode == "snapshot" else [])
    entries, targets = [], set()
    for source, target, _ in payload:
        if not source.resolve().is_relative_to(installer.LIBRARY.resolve()) or not source.is_file():
            raise ValueError("Source resolves outside canonical skills or is not a file: " + str(source))
        relative = target.relative_to(project).as_posix()
        owned_path(project, relative)
        key = path_key(target)
        if key in targets:
            raise ValueError("Duplicate generated target: " + relative)
        targets.add(key)
        entries.append({"path": relative, "source": source.relative_to(installer.ROOT).as_posix(),
                        "sha256": digest(source)})
    manifest = {"schema_version": 1, "generated_by": "scripts/build_project_template.py",
                "hash_mode": "UTF-8 universal newlines for text; raw bytes otherwise",
                "categories": profile["categories"], "include_skills": profile.get("include_skills", []),
                "skills": selected, "targets": ["claude", "codex"] if mode == "snapshot" else [],
                "files": sorted(entries, key=lambda x: x["path"])}
    if mode == "shared":
        manifest["mode"] = "shared"
    return payload, manifest


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=installer.ROOT / "templates/project")
    parser.add_argument("--mode", choices=("shared", "snapshot"), help="Override the catalog starter mode")
    parser.add_argument("--check", action="store_true", help="Read-only verification of generated files and manifest")
    parser.add_argument("--prune", action="store_true", help="Remove only unchanged files previously owned by the manifest")
    args = parser.parse_args(argv)
    if args.check and args.prune:
        parser.error("--check and --prune are mutually exclusive")
    project = args.project_root.resolve()
    try:
        payload, manifest = expected(project, args.mode)
        manifest_path = project / MANIFEST
        if manifest_path.is_symlink() or not manifest_path.resolve().is_relative_to(project):
            raise ValueError("Manifest resolves outside the project")
        if manifest_path.exists() and not manifest_path.is_file():
            raise ValueError("Manifest target is not a file")
        temporary = manifest_path.with_suffix(".json.tmp")
        if temporary.exists() or temporary.is_symlink():
            raise ValueError("Manifest temporary path already exists")
        old = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
        previous = previous_entries(project, old, manifest["generated_by"])
        pending, conflicts = [], []
        current = {path_key(owned_path(project, x["path"])): x for x in manifest["files"]}
        for source, target, _ in payload:
            relative = target.relative_to(project).as_posix()
            key = path_key(target)
            if target.exists() and not target.is_file():
                raise ValueError("Generated file target is a directory: " + relative)
            if target.is_file():
                value = digest(target)
                if value == current[key]["sha256"]:
                    continue
                if key not in previous or value != previous[key]["sha256"]:
                    conflicts.append(relative)
            pending.append((source, target))
        stale = []
        for key, entry in previous.items():
            # A case variant or in-project junction alias may denote a current file.
            # Such a file is never stale, regardless of the manifest's spelling.
            if key in current:
                continue
            relative = entry["path"]
            target = owned_path(project, relative)
            if target.exists():
                if not target.is_file() or digest(target) != entry["sha256"]:
                    conflicts.append(relative)
                stale.append(target)
        if conflicts:
            raise ValueError("Locally modified generated files; no files written: " + ", ".join(conflicts))
        if stale and not args.prune and not args.check:
            raise ValueError("Obsolete managed files remain; review and use --prune")
        manifest_matches = old == manifest
        if args.check:
            if pending or stale or not manifest_matches:
                print(f"STALE: changed/missing={len(pending)} obsolete={len(stale)} manifest_matches={manifest_matches}",
                      file=sys.stderr)
                return 1
            print(f"OK: mode={manifest.get('mode', 'snapshot')} skills={len(manifest['skills'])} managed_files={len(current)}")
            return 0
        # Every path, conflict and ownership decision was checked before any mutation.
        for source, target in pending:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
        for target in stale:
            target.unlink()  # Individual verified owned files only; never recursively delete a directory.
        project.mkdir(parents=True, exist_ok=True)
        temporary.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temporary.replace(manifest_path)
        print(f"Built mode={manifest.get('mode', 'snapshot')} skills={len(manifest['skills'])}; copied={len(pending)} pruned={len(stale)}")
        return 0
    except (ValueError, OSError, KeyError, UnicodeError) as exc:
        print("ERROR: " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

