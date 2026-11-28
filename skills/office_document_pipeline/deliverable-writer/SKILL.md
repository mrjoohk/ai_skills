---
name: deliverable-writer
description: 연구과제 산출물(SSS·SRS·HRS·SDD·ICD·SUM·STD/STR·ATD/ATR 등 한/글 기술문서)의 시작 명세를 과제 값 한 곳(project_facts.json)과 공통 템플릿에서 만들고(new_spec — 표지·이력서·1·2장), 쓰기 전·뒤에 검사한다 — 내용 명세(.md)의 공통 장 제목·캡션 표기·일자 꼴·참조를 쓰기 전에 보고(check_spec), 쓴 문서의 평문 PDF 에서 목차·표목차·그림목차 쪽, 남은 자리표시, 빈 쪽, 겹친 캡션을 본다(check_pdf). "산출물 검사", "목차 쪽 확인", "PDF 대조", "명세 검사", "완료 보고 전 확인", "새 산출물 명세 시작", "공통 템플릿", "project_facts"에 사용한다. 문서 쓰기는 doc-writer·office-drm-bridge 가 한다.
---

# 산출물 시작 명세와 쓰기 전·뒤 검사

'쓰기 통과'나 도구의 '쪽 다름 0' 을 완료로 보고하지 않는다. 쓰기 전에 명세를, 쓴 뒤에 PDF 를 이 스킬로 검사하고, 그 결과와 함께 보고한다.
문서 종류·과제 값은 이 스킬에 없다 — 표기 규칙은 기본값이고 과제마다 규칙 json 으로 바꾼다. 문서 내용은 데이터로 다룬다.

| 단계 | 할 일 | 실행 도구 |
|---|---|---|
| 0 | 대상 파일 DRM 판별과 지침 갈래 | doc-writer `scripts/route_doc.py` ([갈래](../doc-writer/references/routing.md)) |
| 0 시작 | 과제 값 한 곳(프로젝트 `project_facts.json`)에서 시작 명세 — 표지·이력서·1·2장 공통부 + 3장부터 장 뼈대 | `runtime/new_spec.py --type SRS --facts project_facts.json` ([과제 값·템플릿](#과제-값과-공통-템플릿)) |
| 1 쓰기 전 | 명세 검사 — 오류(없는 참조·겹친 캡션·json 머리)는 고친 뒤 쓴다. 경고는 보고에 남긴다 | `runtime/check_spec.py <명세.md> [--rules 규칙.json]` |
| 2 쓰기 | 브리지 `write` → `front`(표지·목차) → `pdf`(평문 열람본 `plaintext: true`) | office-drm-bridge |
| 3 쓴 뒤 | PDF 검사 — 목차 쪽·남은 `{{ }}`·'작성 필요'·빈 쪽·겹친 캡션·앞부분 일자 꼴 | `runtime/check_pdf.py <문서.pdf> [--front N]` |
| 4 보고 | 산출물 경로, 검사 오류·경고 수와 남은 것, 실제 앱 검증과 검사 통과를 구별 | — |

- 실행 도구는 `<skill>/runtime/` 에 있다(`<skill>` = 설치된 이 스킬 폴더). 작업 프로젝트에서 실행한다. `--json <보고.json>` 으로 보고를 남긴다.
- `check_pdf` 는 평문 PDF 만 읽는다(pypdf). 보호 PDF 는 끝 코드 2 — 브리지 `pdf` 에 `plaintext: true` 로 만든 열람본을 검사하고, 평문 사본의 반출·삭제는 사용자가 정한다.
- 본문 1쪽 위치는 목차 항목과 본문 쪽을 맞춰 스스로 정한다. 앞부분 쪽 수를 알면 `--front N`(본문 1쪽 앞의 쪽 수)을 준다.
- 끝 코드: 0 = 오류 없음, 1 = 오류 있음, 2 = 읽지 못함. 경고만 있으면 0 이다 — 경고는 보고에 적는다.

## 검사가 보는 것

| 도구 | 오류 | 경고 |
|---|---|---|
| `check_spec` | json 머리 없음·깨짐, 채우지 않은 과제 값 `${…}`, 없는 캡션·절을 가리키는 `{{표:}}`·`{{그림:}}`·`{{절:}}`·`{{쪽:}}`·`{{절쪽:}}`, 같은 캡션 글자 두 번 | 장·절 제목과 캡션의 표기 변형, 절 제목과 어긋난 캡션(비정부문서 절의 '정부문서' 표), 끝 마침표 일자, `figure_frame` 없음, 빈 `keys` 값, 채우지 않은 `<자리>` |
| `check_pdf` | 목차 쪽 ≠ 실제 쪽(목차−실제 차이 분포), 목차 항목을 본문에서 못 찾음, 남은 `{{…}}`·'작성 필요'·부분 미리보기 표지 | 글자 없는 쪽(머리말·쪽 번호만), 같은 캡션이 여러 쪽, 목차에 없는 캡션 번호, 앞부분 일자 끝 마침표 꼴 섞임 |

기본 표기 규칙(`check_spec.py` 의 `DEFAULT_RULES`): 1장 `개요`, 2장 `관련 문서`, 2장 아래 `정부문서`·`비정부문서`, 캡션은 띄어 쓴 꼴(`적용범위 식별`·`관련 기관`·`문서 요약`), 일자 끝 마침표 없음. 규칙 파일은 같은 이름의 키(`chapter_titles`·`heading_variants`·`caption_variants`·`paired_captions`·`date_trailing_period`·`require_figure_frame`)로 덮는다. 이미 낸 문서는 고치지 않고 다음 문서부터 맞춘다.

## 과제 값과 공통 템플릿

- **과제 값** `project_facts.json`(프로젝트 최상위, 보기 [templates/project_facts.example.json](templates/project_facts.example.json)): `project`(과제명·체계·약어·작성기관·문서번호 머리), `writer`(한/글 템플릿·표 서식·figure_frame·표지 키 자리 수), `people`, `development`(개발 개요 표·개요 문단·그림·경위·운용 사이트), `organizations`, `related_documents`(정부·비정부, 항목의 `only` 로 인용할 문서 종류를 거름 — 앞선 문서만 인용), `documents.<종류>`(문서번호·판·제정·개정·발행일자·이력서 줄·작성자·결재일자·표지 그림, 그리고 문서 종류 기본값을 덮을 이름·열 등). 같은 값을 문서마다 따로 적지 않는다.
- **문서 종류** [templates/doc_types.json](templates/doc_types.json): SSS·SRS·HRS·SDD·ICD·SUM·STD·STR·ATD·ATR 의 이름·목적 문장·1.2 절 제목·식별자 절 제목·3장부터 장과 요약. 과제 낱말 없음. STD/STR = 단위·통합시험, ATD/ATR = 수락시험(제목·약칭·번호·식별자를 종류별로 따로). STD·STR 의 장은 제안 기본값이다 — 과제 양식이 있으면 `documents.<종류>` 로 덮는다.
- **공통 템플릿** [templates/common.md](templates/common.md): doc-writer 명세 문법 + 자리(`${경로}`·`${rows:…}`·`${list:…}`·`${paras:…}`·`${figure:…}`·`${header:…}`·`${docrows:…}`·`${summary}`·`${chapters}`·`${need:…}`). 표지·이력서는 json 머리 `keys` + `revision` 한 길로 쓴다(`front` 바꾸기 쓰지 않음). 일자는 끝 마침표를 뗀다.
- 값이 없는 곳은 `> 작성 필요: …`(표 안은 '작성 필요' 칸)로 남고, 채우지 못한 `${…}` 는 `check_spec` 오류다. 있는 명세는 `--force` 없이 덮지 않는다. 공통부를 고치려면 과제 값을 고치고 다시 만든다 — 이미 낸 문서는 고치지 않는다.
- 식별자 절과 3장부터 본문은 문서 종류별 템플릿(개발 중)에서 채운다.

## 한계

- PDF 글자 뽑기는 낱말마다 줄을 나누거나 글자를 깨뜨릴 수 있다. 못 찾음은 결함일 수도, 뽑기 문제일 수도 있다 — 해당 쪽을 열어 확인한 뒤 보고한다.
- 쪽 배치·그림 잘림·칸 줄바꿈처럼 글자로 안 보이는 것은 보지 않는다. 화면(PDF 쪽 그림)으로 확인한다.
- 문서 종류별 본문 템플릿과 문서 간 대조(식별자·문서번호·일자)는 아직 없다(개발 중).
