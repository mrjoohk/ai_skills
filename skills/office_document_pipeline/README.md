# Office·한글 문서 작업

입력·서식 확인 → doc-writer의 Office·한글 모드로 판독/편집/작성 → 저장 후 내용·보호 상태 검증. 문서 앱 작업은 Windows 세션을 포함해 office-drm-bridge 워커 요청이 기본이며, 스킬 개발·시험 또는 사용자가 직접 실행을 지시한 경우에만 도구를 직접 호출한다.

| 스킬 | 정본 |
|---|---|
| doc-writer | [doc-writer/SKILL.md](doc-writer/SKILL.md) |
| office-drm-bridge | [office-drm-bridge/SKILL.md](office-drm-bridge/SKILL.md) |
| sdd-uml | [sdd-uml/SKILL.md](sdd-uml/SKILL.md) |
| icd-writer | [icd-writer/SKILL.md](icd-writer/SKILL.md) |
| deliverable-writer | [deliverable-writer/SKILL.md](deliverable-writer/SKILL.md) |

doc-writer 하나가 공통 진입점이며 앱별 백엔드는 하위 모듈로 유지한다. templates/technical-report/에 프로젝트 정보가 없는 HWPX 패키지·XML·스타일 프로파일·표 서식을 포함한다. 공용 설치는 스킬 정본을 사용자 경로에 연결하며 프로젝트 tools/·서식을 자동 복사하지 않는다. 프로젝트 copy 설치에서는 실행 도구를 tools/, 서식을 document_templates/로 배포한다. 실제 한글 앱 열림·조판은 사용 환경에서 검증한다.

HWP 실측 드라이버는 `doc-writer/backends/hwp/e2e/hwpx_drm_e2e.py`에 포함한다. `--help`와 가짜 COM 검사는 앱을 열지 않는다. E1~E6 실제 실행은 현재 프로젝트의 입력·실측 환경을 확인한 뒤 명시적으로 수행한다. `tools/test_hwpx`의 배치·PoC를 공용 런타임 의존성으로 두지 않는다. [최신 비교·반영](../../docs/office-drm-bridge-update-2026-10-31.md).

sdd-uml은 소스코드·분석 문서 → 설계 모델 → SDD 4·5장 PlantUML 그림·검사 → doc-writer 명세를 만든다. 그리기 엔진 backends/plantuml/(고정 jar 포함), 작성기 runtime/, 서식 프로파일 templates/sdd-v1/ 이 스킬 하나에 들어 있다(프로젝트 document_templates/<id> 의 프로파일이 먼저). 한/글 쓰기는 doc-writer에, Windows 밖 세션의 그리기·쓰기는 office-drm-bridge 워커의 `sdd`·`write` 연산에 맡긴다. 설치는 `--pipeline sdd-uml`.

icd-writer는 프로젝트의 ICD 작성 규격대로 ICD 그림(구성도·망 구성도·송수신 절차·상태도)을 그리고 검사한다 — 그리기 엔진·lint 는 같은 skills 폴더의 sdd-uml 을 쓰고, 그림 견본·공통 스타일 templates/icd-v1/, 도구 runtime/(icd_render_check·icd_spec_sizes·struct2icd)을 싣는다. 규격·템플릿 명세·기준 대응표는 프로젝트에 둔다. Windows 그리기는 워커의 `icd`, 한/글 쓰기는 `write`. 설치는 `--pipeline icd`.

deliverable-writer는 산출물 한/글 문서의 시작 명세(runtime/new_spec.py — 과제 값 project_facts.json + templates/common.md·doc_types.json → 표지·이력서·1·2장)와 쓰기 전·뒤 검사를 맡는다 — 명세 검사 runtime/check_spec.py(공통 장 제목·캡션 표기·일자·참조), 평문 PDF 검사 runtime/check_pdf.py(목차·표목차·그림목차 쪽, 남은 자리표시, 빈 쪽, 겹친 캡션). 과제 값·문서 종류는 싣지 않고 표기 규칙은 규칙 json 으로 바꾼다. 문서 종류별 본문 템플릿은 개발 중이다. `office-documents` 설치에 포함된다.

[전체 스킬 목록](../../docs/skill-catalog.md) · [파이프라인 설치 정의](../pipelines.json)
