#!/usr/bin/env python3
"""Install user skill links and merge portable guidance, preserving existing text."""
import argparse
import os
from pathlib import Path
import sys

import install_skills as installer

BEGIN = "<!-- ai-skills:shared:start -->"
END = "<!-- ai-skills:shared:end -->"
DEFAULTS_BEGIN = "<!-- ai-skills:defaults:start -->"
DEFAULTS_END = "<!-- ai-skills:defaults:end -->"
GUIDANCE = """## Shared workspace skills

- Resolve the shared library from `AI_SKILLS_HOME` when set (an absolute path to the ai_skills repository). Otherwise, walk from the actual working project upward and use the nearest `ai_skills/skills/pipelines.json`; when working in ai_skills itself, use its own catalog. Do not hard-code a drive, username or PC-specific workspace path.
- If a library is found, read the `GLOBAL_RULES.md` beside its ai_skills repository when present, and the actual project's `PROJECT_RULES.md` when present. Use `skills/pipelines.json` to locate a requested skill; read only the relevant SKILL.md and its needed resources. If the library is unavailable, report that limitation and continue unaffected work.
- Shared skills are registered through user-level skill-folder links. A path mentioned in these instructions alone does not register a skill with the runtime. Prefer the canonical shared skill over an outdated project copy; preserve project-specific skills and custom changes.
- Keep the actual working project separate from the shared library. Run skill tools from the project directory; use `--project-root` or `AI_PROJECT_ROOT` when the working directory is ambiguous. Inputs, outputs and project state belong to that project. Never infer the working project from a shared script's installation path.
- Edit the shared library only when the request includes maintaining shared skills. Routine project work must not change the library's instructions or bundled resources. A shared update affects every linked project; use an explicit project snapshot when a fixed version is required.
- Machine resources: when the workspace root has `resource_lease.toml`, sessions of every project share that PC's GPU and CPU through it. Run each GPU job (including batches of local LLM calls through Ollama) and each CPU-heavy job longer than about a minute through the `resource-lease` skill (`skills/general/resource-lease/scripts/resource_lease.py run ...`; add `--gpu --ollama` for Ollama clients). Check its `status` before GPU work, size workers to the leased CPU, and never stop another session's job.
"""


def merge_block(text, begin, end, body):
    """Replace exactly the marked block, or append it without changing user text."""
    block = begin + "\n" + body.strip() + "\n" + end
    if text.count(begin) != text.count(end) or text.count(begin) > 1 or text.find(begin) > text.find(end):
        raise ValueError("Malformed shared-skills managed block; preserve and review it")
    if begin in text:
        before, rest = text.split(begin, 1)
        return before + block + rest.split(end, 1)[1]
    return text + ("\n\n" if text and not text.endswith("\n\n") else "") + block + "\n"


def merge_guidance(text):
    return merge_block(text, BEGIN, END, GUIDANCE)


def common_defaults():
    """The starter pack's GLOBAL_RULES.md without its title."""
    text = (installer.ROOT / "templates/project/GLOBAL_RULES.md").read_text(encoding="utf-8")
    title, _, body = text.partition("\n")
    if not title.startswith("# ") or not body.strip() or BEGIN in body or DEFAULTS_BEGIN in body:
        raise ValueError("Unexpected structure in templates/project/GLOBAL_RULES.md")
    return body.strip()


def merge_workspace_rules(text):
    """Workspace GLOBAL_RULES.md: the common defaults, which projects read *instead of* their own copy.

    The shared block belongs to the user-level guidance, which is what leads a session to this file; older versions
    of this script also put it here, so take that copy out.
    """
    merged = merge_block(text or "# GLOBAL_RULES.md\n", DEFAULTS_BEGIN, DEFAULTS_END, common_defaults())
    if BEGIN not in merged and END not in merged:
        return merged
    before, rest = merge_guidance(merged).split(BEGIN, 1)
    after = rest.split(END, 1)[1].strip()
    return before.rstrip() + "\n" + ("\n" + after + "\n" if after else "")


def guidance_paths(workspace, home, target, codex_home=None):
    paths = [workspace / "GLOBAL_RULES.md"]
    if target in ("both", "codex"):
        paths.append((codex_home or home / ".codex") / "AGENTS.md")
    if target in ("both", "claude"):
        paths.append(home / ".claude/CLAUDE.md")
    return paths


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace-root", type=Path, default=installer.ROOT.parent)
    parser.add_argument("--user-home", type=Path)
    parser.add_argument("--codex-home", type=Path, help="Override CODEX_HOME for Codex global guidance")
    parser.add_argument("--target", choices=("codex", "claude", "both"), default="both")
    parser.add_argument("--pipeline", default="all")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--dry-run", action="store_true")
    modes.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    workspace = args.workspace_root.resolve()
    home = (args.user_home or Path.home()).resolve()
    configured = args.codex_home or (os.environ.get("CODEX_HOME") if args.user_home is None else None)
    codex_home = Path(configured).expanduser().resolve() if configured else home / ".codex"
    try:
        if (workspace / "ai_skills").resolve() != installer.ROOT.resolve():
            raise ValueError("Workspace root must contain this ai_skills checkout")
        pending = []
        for path in guidance_paths(workspace, home, args.target, codex_home):
            if path.is_symlink() or (path.exists() and not path.is_file()):
                raise ValueError("Guidance target is not a regular file: " + str(path))
            # Parent links could redirect a user-home or workspace write unexpectedly.
            boundary = (workspace if path.parent == workspace else
                        codex_home if path.parent == codex_home else home)
            if not path.resolve().is_relative_to(boundary):
                raise ValueError("Guidance target escapes its selected root: " + str(path))
            for parent in path.parents:
                if parent.exists() and not parent.is_dir():
                    raise ValueError("Guidance parent is not a directory: " + str(parent))
                if parent == boundary:
                    break
            old = path.read_text(encoding="utf-8-sig") if path.exists() else ""
            new = merge_workspace_rules(old) if path.parent == workspace else merge_guidance(old)
            if old != new:
                pending.append((path, new))
        install_args = ["--scope", "user", "--mode", "link", "--target", args.target,
                        "--pipeline", args.pipeline, "--user-home", str(home)]
        # Preflight *both* the links and guidance before making the first change.
        result = installer.main([*install_args, "--check" if args.check else "--dry-run"])
        if result:
            return result
        for path, _ in pending:
            print(("MISSING/DIFFERENT: " if args.check else "MERGE: ") + str(path))
        if args.check:
            return 1 if pending else 0
        if args.dry_run:
            return 0
        result = installer.main(install_args)
        if result:
            return result
        for path, new in pending:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(new, encoding="utf-8", newline="\n")
        print("Shared skills configured; existing instructions and skill copies were preserved.")
        return 0
    except (OSError, ValueError) as exc:
        print("ERROR: " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
