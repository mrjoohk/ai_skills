# 공용 스킬 전환 · 2026-10-31

목표: 프로젝트마다 스킬을 복사하는 기본 운영을 ai_skills 정본 + PC당 사용자 링크 설치로 바꾼다. 기존 사본·사용자 수정은 보존하고 프로젝트별 입력·산출물 기준을 유지한다.

## 작업 계약

- 메인: 경로 탐색·설정 도구, 공통 지침·템플릿·catalog, 실제 PC 설치, 통합 검사.
- 설치기 worker: install_skills.py와 설치 검사. copy 호환 및 user/link preflight.
- 실행경로 worker: doc-writer·sdd-uml·bridge 코드와 검사. 설치위치와 프로젝트 기준 분리.
- 정본·사용자 설정은 메인이 통합한다. 보호 문서·COM 실제 실행은 이번 경로 수정 검증에 포함하지 않는다.

## 공통 계약

- `AI_SKILLS_HOME`: ai_skills 저장소의 절대 경로. 없으면 프로젝트부터 상위로 `ai_skills/skills/pipelines.json`을 찾는다.
- `AI_PROJECT_ROOT` / 실행 도구의 `--project-root`: 실제 입력·출력 프로젝트 기준. 스킬 설치 경로와 별개다.
- Codex는 사용자 `.agents/skills`, Claude Code는 사용자 `.claude/skills`에 스킬별 링크를 둔다.
- 프로젝트 copy 설치는 고정 버전·독립 배포용으로 유지한다. 기존 프로젝트 사본은 자동 삭제하지 않는다.

## 사용

라이브러리 루트에서 PC마다 한 번 실행한다. 사전 검사는 아무것도 변경하지 않는다.

```powershell
python -B scripts/setup_shared_skills.py --dry-run
python -B scripts/setup_shared_skills.py
python -B scripts/setup_shared_skills.py --check
python -B scripts/workspace_paths.py --start <프로젝트> --skill doc-writer
```

기본 시작 팩은 `project_template.mode=shared`이며 스킬 사본이 없다. `build_project_template.py --mode snapshot --project-root <별도_팩>`은 기존의 런타임별 21개 스킬 사본을 제공한다. user/link는 기존 사본·다른 링크를 덮어쓰지 않고 충돌을 보고한다. Windows 심볼릭 링크 권한이 없으면 정션을 사용한다. 사용자 지침은 표시된 공용 블록만 갱신하며 CODEX_HOME도 지원한다.

공용 설치는 프로젝트별 `tools/`·문서 서식을 자동 배포하지 않는다. 선택한 문서 번들 서식만 문서 작업 때 프로젝트 `document_templates/<id>/`에 준비한다. 스킬 코드·그리기 엔진·프로파일은 공용 정본에서 읽고 명세·그림·문서는 프로젝트 안에 둔다. 기존 사용자 서식·수정본은 보존한다.

## 적용 상태

- 사용자 `.agents/skills/`와 `.claude/skills/`에 각각 정본 링크 37개 설치 완료. 실제 경로·SKILL.md 존재를 대조했다.
- 작업공간 GLOBAL_RULES.md와 사용자 `.codex/AGENTS.md`, `.claude/CLAUDE.md`에 공용 탐색·실행 지침 병합. 기존 내용 보존.
- 기본 시작 팩의 이전 manifest와 지문이 같은 생성 파일 242개만 정리. 사용자 추가·수정 파일은 자동 삭제하지 않는다. shared manifest의 관리 스킬 사본 수는 0이다.
- 기존 다른 프로젝트의 사본은 유지했다. 조사 당시 16개 폴더(0.PROJECT_TEMPLATE 포함), 19개 런타임 경로에 공용 스킬과 같은 이름의 사본이 있었다. 현재 공통 지침은 정본을 우선하며, 사본을 정리하려면 프로젝트 수정 여부를 별도로 검토한다. 외부 0.PROJECT_TEMPLATE의 내용도 이번에 덮어쓰지 않았다. 새 프로젝트용 정본 시작 팩은 ai_skills/templates/project다.

## 검증

- scripts 설치·설정·경로·템플릿: 57개, 실패·오류·건너뜀 0.
- doc-writer runtime: 251개 통과. 같은 공용 정본으로 두 독립 프로젝트의 가짜 쓰기 결과를 검증했다.
- bridge: 171개 실행, 실패·오류 0. 기존 경로 탈출 음성 검사 1개는 Windows 심볼릭 링크 생성 권한(WinError 1314)이 없어 건너뛰었다. 설치기의 실제 Windows 정션 검사와 경로 탈출 검사는 별도로 통과했다. 고정 코드 지문 갱신 후 재검증.
- 기본 시작 팩 `--check`, 실제 공용 설정 `--check`, 양쪽 링크 37/37 일치, Git diff 공백 검사 통과.
- SDD runtime 전체: 84개 실행, 실패·오류 0. Java 실제 그림 렌더 검사를 포함했다. Windows 밖의 폰트 제한 검사 1개는 이 Windows PC에서 적용되지 않아 건너뛰었다.
- 합계 563개 실행, 실패·오류 0, 환경 조건에 따른 건너뜀 2개. 실제 Office·한글 COM 저장·재열기는 이번 경로 변경 검사에 포함하지 않았다.
