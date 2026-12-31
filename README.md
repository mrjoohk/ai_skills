# AI Skills Library

스킬 **42개**를 파이프라인과 작업 흐름에 따라 **8개 분류 폴더**로 관리합니다.
정본은 `skills/<분류>/<스킬>/`입니다. 같은 스킬을 여러 파이프라인에 복제하지 않습니다.

## 파이프라인별 폴더

| 폴더 | 용도 | 정본 스킬 수 |
|---|---|---:|
| [skills/engineering_pipeline/](skills/engineering_pipeline/README.md) | 엔지니어링 설계·구현·평가 | 15 |
| [skills/coding_agent_pipeline/](skills/coding_agent_pipeline/README.md) | 외부 코딩 에이전트 연계 | 3 |
| [skills/proposal_pipeline/](skills/proposal_pipeline/README.md) | 연구 제안서 작성 | 8 |
| [skills/office_document_pipeline/](skills/office_document_pipeline/README.md) | Office·한글 문서 작업 | 5 |
| [skills/domain_audits/](skills/domain_audits/README.md) | 도메인별 감사 | 3 |
| [skills/agent_orchestration/](skills/agent_orchestration/README.md) | 에이전트 오케스트레이션 | 2 |
| [skills/artifact_workflows/](skills/artifact_workflows/README.md) | HTML 산출물 생성 | 2 |
| [skills/general/](skills/general/README.md) | 범용 문서화·PC 자원 예약·작업 마감·브라우저 | 4 |

각 분류의 README에 실행 흐름과 공용 스킬 참조를 기록했습니다.
공용 설계·요약 스킬은 [pipelines.json](skills/pipelines.json)에서 필요한 파이프라인에 함께 연결합니다.

## 자료 찾기

- [공통 규칙·프로젝트 폴더 구조·work-cycle](docs/global-rules-review-2026-12-30.md): GLOBAL_RULES 검토 결과, 새 프로젝트 생성기, 작업 단위 마감 스킬.
- [지침·워크플로우·스킬 구성 검토](docs/workflow-review-2026-12-31.md): 커밋 직전 검사, 승인 읽는 법, 설계 단계 정본, 스킬 설명, 남은 일.
- [다른 PC의 스킬 개선안 검토](docs/skill-proposal-review-2026-12-31.md): 채택·보류 판정과 순서
- [icd-writer 스킬 추가·office-drm-bridge v1.6](docs/icd-writer-skill-2026-11-02.md): ICD 그림·검사 스킬(sdd-uml 엔진), 워커 연산 `icd`.
- [office-drm-bridge v1.5 Office 그림 내보내기](docs/office-drm-bridge-update-2026-11-02.md): `render` — PowerPoint 슬라이드·Word 쪽·Excel 차트를 그림으로(기본 quarantine).
- [drmHWP 최신 브리지·HWP 비교](docs/office-drm-bridge-update-2026-10-31.md): 최신본 일치 확인, test_hwpx 의존성 점검과 누락 E2E 드라이버 포함.
- [공용 스킬 전환](docs/shared-skills-2026-10-31.md): 정본 한 벌·사용자 링크, PC별 경로 탐색, 프로젝트 입력·출력 분리.
- [sdd-uml 스킬 추가·doc-writer 갱신](docs/sdd-uml-skill-2026-10-27.md): SDD 4·5장 UML 다이어그램 스킬(backend·runtime·프로파일 구조), 그림 파일 끼워 넣기.
- [office-drm-bridge 비교·반영](docs/office-drm-bridge-update-2026-10-27.md): 그림 경로 검사 보강, 현재 보호·설치 계약 유지, 작성기 지원 한계.
- [배포·조회·선택형 UF 뷰 개선](docs/workflow-improvements-2026-10-27.md): 두 런타임 설치, 시작 팩 배포본, 감사 처분 기준.
- [공통 지침·태스크 분담 개선](docs/global-rules-review-2026-10-26.md): 가벼운 기본 규칙과 선택형 추적, 메인·서브에이전트 운영.

- [문서 스킬 통합·범용화 내역](docs/document-skill-consolidation-2026-10-25.md): 작성 진입점 통합과 선택형 템플릿.
- [스킬 전체 목록](docs/skill-catalog.md): 용도·정본 경로·리소스 수.
- [템플릿 목록](docs/template-catalog.md): 스킬 전용 템플릿과 [프로젝트 시작 팩](templates/project/README.md).
- [프로젝트 스킬 반영 내역](docs/project-skill-update-2026-10-25.md): drmHWP·surak 비교, 작성 도구·시험 배포.
- [이전 비교·최신화 보고서](docs/skill-update-2026-10-25.md): 현재본·skillset1·skillset2 비교와 채택 근거.
- [Engineering 매뉴얼](docs/guides/Engineering_MANUAL.md), [외부 코딩 에이전트 매뉴얼](docs/guides/Pipeline_MANUAL.md), [조합 가이드](docs/guides/Skill_Combination_Usage_Guide.md).
- [초안](drafts/README.md) · [대체 버전](variants/README.md) · [생성 예제](examples/) · [설계 참고](docs/design/) · [기존 검토](review_docs/).

`compare/skillset1`과 `compare/skillset2`는 비교 입력으로 보존했습니다.
사용 스킬과 초안·과거 버전을 함께 자동 설치하지 않습니다.

## 공용 설치 (기본)

여러 프로젝트가 같은 스킬을 사용하면 이 저장소 한 벌을 프로젝트들의 형제 폴더 `ai_skills/`로 둡니다. 아래 설정을 PC마다 한 번 실행합니다. 사용자 `.agents/skills/`(Codex)와 `.claude/skills/`(Claude Code)에 각 정본을 연결하며, 기존 폴더·다른 링크·사용자 지침은 보존합니다. Windows에서는 심볼릭 링크 권한이 없으면 정션을 사용합니다.

```powershell
python -B scripts/setup_shared_skills.py --dry-run
python -B scripts/setup_shared_skills.py
python -B scripts/setup_shared_skills.py --check
```

설정기는 작업공간 `GLOBAL_RULES.md`와 사용자 전역 지침에 공용 탐색 블록을 병합합니다. 작업공간 `GLOBAL_RULES.md`에는 [공통 규칙](templates/project/GLOBAL_RULES.md) 본문도 함께 넣습니다. 드라이브·사용자명·작업공간 경로는 지침에 넣지 않습니다. `AI_SKILLS_HOME`이 설정되어 있으면 해당 ai_skills 저장소를 사용하고, 없으면 작업 프로젝트부터 상위 폴더로 `ai_skills/skills/pipelines.json`을 찾습니다. 작업공간 밖의 worktree에는 `AI_SKILLS_HOME`을 설정합니다. PC에서 저장소를 옮기면 이 설정을 다시 실행하기 전에 기존 링크 위치를 검토합니다. 다른 위치를 가리키는 링크는 자동 교체하지 않습니다.

경로만 읽기 전용으로 확인할 수도 있습니다.

```powershell
python -B scripts/workspace_paths.py --start <프로젝트_경로> --skill doc-writer
```

공용 스킬 도구는 실제 프로젝트에서 실행하며, 문서·SDD 도구의 `--project-root` 또는 `AI_PROJECT_ROOT`로 프로젝트를 명시할 수 있습니다. 정본 변경은 연결된 모든 프로젝트에 반영됩니다. 스킬 메뉴에서 보이지 않으면 새 세션에서 확인합니다. 도구가 읽는 사용자 설정을 사용할 수 없는 격리 환경에는 스킬을 별도로 제공해야 합니다.

링크 설치만 필요하면 `scripts/install_skills.py --scope user --mode link --pipeline all --target both`를 사용합니다. `--dry-run`과 `--check`는 읽기 전용입니다. `--user-home`은 격리된 사용자 홈 지정용입니다. 전역 Codex 지침 위치는 CODEX_HOME을 따르며 --codex-home으로 명시할 수도 있습니다.

## 프로젝트 고정 배포

분류된 정본을 프로젝트의 `.claude/skills/<name>/`(Claude) 또는 `.agents/skills/<name>/`(Codex)로 평탄화하여 설치합니다. `--target`은 `claude`(기본값), `codex`, `both`를 지원합니다.
설치본을 고치는 대신 이 저장소의 `skills/`를 수정하고 필요한 프로젝트에 다시 배포합니다.

```powershell
python scripts/install_skills.py --pipeline engineering --target both --project-root <프로젝트_경로> --dry-run
python scripts/install_skills.py --pipeline engineering --target both --project-root <프로젝트_경로>
python scripts/install_skills.py --pipeline engineering --target both --project-root <프로젝트_경로> --check
```

`--pipeline` 선택값: `engineering`, `coding-agent`, `proposal`, `office-documents`, `sdd-uml`, `icd`,
`domain-audits`, `orchestration`, `artifacts`, `general`, `all`.
`--category engineering_pipeline --category agent_orchestration`처럼 정본 분류별로 선택할 수도 있습니다. `--pipeline`과 `--category`는 함께 쓰지 않으며, `--include-skill <이름>`으로 공용 의존 스킬을 추가합니다. `--check`는 선택한 파일의 누락·차이를 확인하고 아무것도 쓰지 않습니다.
`office-documents`와 `all` 설치에는 doc-writer 실행 도구와 한글 모듈·시험의 `tools/`, 번들 서식의 `document_templates/` 배포도 포함됩니다. `sdd-uml` 설치는 sdd-uml·doc-writer·office-drm-bridge 스킬을 놓습니다 — sdd-uml 스킬 하나에 작성기·PlantUML 엔진·고정 jar·기본 프로파일이 들어 있어 `tools/`가 필요 없고, Windows 밖 세션은 브리지 워커의 `sdd`·`write` 연산으로 그림과 한글 문서를 만듭니다. `icd` 설치는 여기에 icd-writer 스킬(ICD 그림 도구·견본)을 더합니다 — 그리기 엔진은 sdd-uml 의 것을 쓰고, 워커의 `icd` 연산으로 그립니다. `--without-project-tools`로 `tools/`와 `document_templates/` 배포 없이 스킬과 전용 리소스만 설치할 수 있습니다.
기존 설치 파일이 다르면 쓰기 전에 중단합니다. 변경을 검토한 뒤 `--overwrite`로 파일을 갱신할 수 있으며, 프로젝트의 추가 파일은 지우지 않습니다.
이전 분리 스킬의 SKILL.md가 있으면 `--migrate-legacy`로 원본과 같은 진입점만 선택한 런타임의 `.claude/retired-skills/` 또는 `.agents/retired-skills/`에 보관합니다. 수정된 이전 진입점은 자동 변경하지 않고 사전 검사에서 중단합니다.

`doc-writer`의 실행 도구·가짜 COM 시험은 포함되어 있습니다. 기본 한글 서식·표 스타일은 `doc-writer/templates/technical-report/`에 포함하며, 내용 출처·별도 조직 서식·실제 Windows 앱 환경은 대상 프로젝트에서 제공합니다.
브리지의 `insert`·`figpack`도 대상 도구와 지문이 없으면 거절합니다. [Office 배포 조건](skills/office_document_pipeline/office-drm-bridge/references/deployment.md)을 확인합니다.

새 프로젝트는 `python -B scripts/new_project.py --project-root <경로> --name "<이름>"`으로 만듭니다. [templates/project/](templates/project/README.md)의 진입점·프로젝트 규칙·인계 문서 틀과 폴더 구조가 들어가며, 이미 있는 파일은 덮어쓰지 않습니다. 기본 시작 팩은 공용 스킬을 참조하며 스킬 사본을 포함하지 않습니다. 대장·빈 로그·검증 도구는 추적 규약을 선택한 프로젝트만 사용합니다.

시작 팩의 shared 설정과 `skills-manifest.json`은 아래 명령으로 검사합니다. 고정 배포용 24개 스킬 사본이 필요하면 `--mode snapshot --project-root <별도_시작팩>`으로 생성합니다. 사용자가 수정한 배포본은 자동 덮어쓰거나 삭제하지 않습니다. 이전 관리 파일 중 더 이상 필요하지 않은 무수정 파일만 명시한 `--prune`으로 정리합니다.

```powershell
python scripts/build_project_template.py
python scripts/build_project_template.py --check
```

MCP 연계 설정은 다음 생성기를 사용합니다.

```powershell
python scripts/generate_mcp_templates.py --project-root <프로젝트_경로>
```

## 관리 원칙

- 스킬의 `assets/`, `references/`, `reference/`, `scripts/`와 templates·backends·runtime은 해당 스킬 안에 유지합니다.
- 파이프라인을 바꾸면 `skills/pipelines.json`과 해당 분류 README도 함께 갱신합니다.
- 비교본에 일부 파일이 없다는 이유로 현재 정본의 검증 도구를 삭제하지 않습니다.
- 배포 지문·과거 승인·검증 이력은 다른 프로젝트에 그대로 적용하지 않습니다.
- 프로젝트 템플릿의 빈 로그·`.gitkeep`은 필요한 구성 요소입니다.
- 정본 메타데이터는 두 런타임 공용이며 도구 권한은 실행 환경과 태스크의 쓰기 범위에서 정합니다. 스킬 설치가 추가 도구 권한을 부여하지 않습니다.
