"""작업 프로젝트와 스킬 코드 위치를 분리한다.

AI_PROJECT_ROOT/명시 경로가 우선이며, 공용 정본·사용자 링크는 실행 폴더에서
프로젝트 표식을 찾는다. 예전 프로젝트 내부 설치와 tools/ 배치도 지원한다.
"""
import os
from pathlib import Path

SKILL_HOMES = (".claude", ".agents", ".codex")


PROJECT_MARKERS = (".git", "PROJECT_RULES.md", "AGENTS.md", "CLAUDE.md")


def project_root(here, explicit=None, start=None):
    selected = explicit if explicit is not None else os.environ.get("AI_PROJECT_ROOT")
    if selected:
        root = Path(selected).expanduser().resolve()
        if not root.is_dir():
            raise ValueError("작업 프로젝트 폴더가 없다: %s" % root)
        return root
    cwd = Path(start or Path.cwd()).resolve()
    here = Path(here).resolve()
    installed = None
    if (here.name == "runtime" and here.parent.name == "doc-writer" and len(here.parents) > 3
            and here.parents[1].name == "skills" and here.parents[2].name in SKILL_HOMES):
        installed = here.parents[3]
    elif here.name == "doc-writer" and here.parent.name == "tools":
        installed = here.parents[1]
    # User-scoped skills never make the user's home a document project.
    if installed is not None and installed != Path.home().resolve():
        if not cwd.is_relative_to(installed):
            return installed
    folders = []
    for folder in [cwd, *cwd.parents]:
        if folder != cwd and (folder / "ai_skills" / "skills" / "pipelines.json").is_file():
            break
        folders.append(folder)
        if installed is not None and folder == installed:
            break
    for folder in folders:
        if (folder / ".git").exists():
            return folder
    for folder in folders:
        if any((folder / mark).exists() for mark in PROJECT_MARKERS[1:]):
            return folder
    return installed if installed is not None and installed != Path.home().resolve() else cwd
