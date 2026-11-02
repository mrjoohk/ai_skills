# 지침·조회 도구·프로젝트 배포 개선

2026-10-27. 작업 범위는 ai_skills 정본과 프로젝트 시작 팩이다. 앞서 정리한 GLOBAL_RULES의 가벼운 기본값과 메인·서브에이전트 운영을 실제 스킬·검사·배포 경로에 맞췄다. 다른 프로젝트의 규칙·코드·기록은 변경하지 않았다.

## 적용 순서와 결과

| 우선순위 | 반영 |
|---|---|
| 지침 충돌·설치 경로 | 기존 경로·API·ID 유지, 관측 가능한 수락 조건, 필수 질문만 요청. Claude·Codex·둘 다 설치와 읽기 전용 검사 지원 |
| 대장 조회 | open·명시 ID·관련 참조·검색·페이지 조회, 원본 SHA-256과 건수 반환. 수정·ID 발급 없음 |
| 선택형 UF 뷰 | uf.md 정본, 필요할 때만 생성. 부재 SKIP, 명시 필수·기존 뷰는 원문·해시·메타데이터 일치 검사 |
| 감사 처리 | 인용·근거를 확인한 뒤 수락 기준·권한·위험·의존성에 따라 수정·보류. INFO는 관련 checkpoint에서 모아 처리하는 기본값 |
| 프로젝트 시작 팩 | .claude/skills와 .agents/skills에 각각 21개, 정본에서 생성·차이 검사·소유 파일 한정 정리 |

이미 Git으로 관리 중인 저장소에 다시 초기화를 수행하지 않았다. 기존 GLOBAL_RULES·PROJECT_RULES 골격과 Markdown 기본 관례를 재사용했다. 특정 프로젝트의 거대 코드 파일·과거 기록·사용 여부만으로 재사용 스킬을 삭제하는 작업은 이 배포 개선 범위에 포함하지 않았다.

## 지침과 검사의 일치

- 숫자가 필요한 성능 목표에는 수치를 요구하고, 보존 여부·스키마·집합·명시 오류 같은 요구에는 관측 가능한 결과를 쓴다. 관련 없는 단위·shape는 이유와 함께 N/A로 표시한다.
- 기존 REQ 번호 간격을 허용한다. 제목·서술에 나온 참조를 새 선언이나 중복 ID로 세지 않는다. 선언 자체의 중복은 실패한다.
- 기존 코드·테스트 경로와 공개 API를 우선한다. Python UF 구조 검사기는 명시 경로와 unittest assertion을 지원한다. 프로젝트 동작 검사가 실제 수락 근거이며 구조 검사는 이를 대체하지 않는다.
- core-engineering의 전체 직렬 실행·고정 인원·일괄 harness 요구를 의존성·수락 조건·가용 런타임에 맞췄다. 공유 정본·로그·대장은 한 writer가 쓰고, worker는 분리된 결과를 반환한다.
- 감사 severity와 전체 작업 중단을 분리했다. 확인된 필수 기준 실패·권한·데이터 위험은 영향받는 작업을 보류한다. INFO 표기라도 필수 계약 실패이면 즉시 올린다. 기존 프로젝트의 필수 통제는 유지한다.
- verified는 실제 선언된 검증 방법·조건·결과로 판단한다. CI를 실행하지 않았는데 CI 통과로 기록하지 않는다. 현재 정본은 갱신하고 중요한 이전 판단은 supersedes 관계로 보존한다.
- 14개 정본의 호스트 전용 user-invocable·allowed-tools 필드를 제거했다. 스킬 설치로 도구 권한을 부여하지 않으며, 권한과 쓰기 범위는 실행 환경·태스크 계약을 따른다.

## 사용과 배포

[설치기](../scripts/install_skills.py)의 --target은 claude·codex·both를 지원한다. --pipeline 또는 반복 가능한 --category로 선택하고 --include-skill로 공용 의존성을 더한다. --check는 쓰지 않고 선택 파일을 대조한다. 충돌이 있으면 쓰기 전에 멈추며 프로젝트의 추가 파일은 보존한다.

[시작 팩](../templates/project/README.md)에는 engineering_pipeline 15개와 agent_orchestration 2개, repo-doc-writer·cursor-task-formatter·code-reviewer·project-summarizer 4개를 넣었다. 선택형 도메인 감사·Office·제안서 스킬은 별도 설치한다. 활성 정본은 여전히 36개이며 시작 팩의 42개 진입점은 생성된 배포본이다.

```powershell
python scripts/build_project_template.py
python scripts/build_project_template.py --check
```

[manifest](../templates/project/skills-manifest.json)는 소스 경로와 지문을 기록한다. 텍스트 지문은 UTF-8 줄바꿈을 정규화하고 다른 파일은 원시 바이트로 계산한다. 사용자 수정·비정상 경로·정본 밖 원본·중복 대상을 사전 차단한다. --prune은 이전 manifest가 소유하고 지문이 같은 오래된 개별 파일만 삭제한다. 사용자 추가 파일과 디렉터리를 일괄 삭제하지 않는다.

[대장 조회 안내](../templates/project/tools/ledger_query.md)와 [UF 뷰 계약](../skills/engineering_pipeline/uf-designer/references/uf_views.md)을 필요할 때 읽는다. 대장 도구는 내부에서 전체 CSV를 읽어 검증·해시하지만 모델에는 제한된 결과만 전달한다. 관련 조회는 텍스트 속 F/D/M 참조도 해석하므로 공식 관계의 증명으로 사용하지 않는다. UF 뷰 생성은 기존 소유권·계약 바이트를 보존하며 누락된 소유권을 추정해서 채우지 않는다.

## 검증 범위

- 설치·배포 29개, 대장 11개, 요구사항 9개, UF 구조 4개, 비ML 평가 입력 2개, UF 뷰 생성 20개·소비 검사 5개: 총 80개 회귀 통과.
- 별도의 Codex 전용 Office 신규 설치에서 변경된 경로 탐색을 fake 보호 검사 5개로 확인했다. 실제 COM은 호출하지 않았다.
- 정본 36개의 strict 메타데이터 검사 통과. 시작 팩은 각 런타임에 21개 진입점, 242개 관리 파일이 정본 manifest 검사와 일치했다.
- 실제 시작 팩 복사본에서 Codex 경로로 뷰 생성 후 Claude·Codex 경로의 소비 검사 모두 통과했다. 정본 bytes 보존과 빈 대장 조회도 확인했다.
- Windows cp949 강제 pipe 환경의 UTF-8 출력 회귀를 포함했다. 첫 통합 검사에서 발견된 하위 프로세스 인코딩 실패는 수정 후 동일 경로에서 통과했다.
- 생성 배포본의 로컬 링크 56개 중 생성될 형제 문서 링크 4개를 제외한 리소스 누락은 없었다. 변경 Markdown의 링크 검사와 git diff --check도 통과했다.

검증 원문은 세션 산출물 workflow-improvements-2026-10-27/의 test-summary.json·개별 로그·metadata-validation.json·starter-smoke.json·codex-office-install.json·링크 검사 JSON에 보존했다. 구조 검사는 실제 동작·수락 기준 충족을 증명하지 않는다. 실제 에이전트 실행 속도·품질 개선은 별도 벤치마크를 수행하지 않았으므로 수치로 주장하지 않는다.
