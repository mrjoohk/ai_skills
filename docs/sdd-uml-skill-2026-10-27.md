# sdd-uml 스킬 추가·doc-writer 갱신 — 2026-10-27

drmHWP 저장소에서 만든 SDD 4·5장 다이어그램 도구(`tools/sdd-uml`, 규격 SDD-UML v1.0)를 doc-writer 와 같은 꼴(지침·backend·runtime·
템플릿 프로파일)로 나눠 `skills/office_document_pipeline/sdd-uml/` 에 정본으로 옮겼다. 같은 작업에서 doc-writer 정본에 drmHWP 쪽이 더
새것이던 그림 파일 끼워 넣기를 옮겼다. 기존 사용자 수정·커밋하지 않은 변경은 그대로 두었다(커밋하지 않음).

## doc-writer

| 파일 | 반영 |
|---|---|
| `runtime/insert_doc.py` | 블록 명세 `![캡션](그림.png "가로x세로")` — 저장소 안·`bridge/`·`.git` 밖·png·jpg·jpeg·bmp·gif·있는 파일을 InsertPicture(문서에 포함) + 캡션 넣기(drmHWP P-053, 실제 한글 실측 10-27 14:30). 보호 검사는 출처 문서(`hwpx:`)에만 |
| `runtime/tests/test_insert.py` | 그림 파일 줄 해석·거절 사례·넣기 성공/실패 시험 |
| `references/spec.md` | 그림 파일 줄과 끼워 넣기 명세 범위 한 문단 |

[office-drm-bridge 비교·반영](office-drm-bridge-update-2026-10-27.md)의 '작성기 지원 한계'(작성기가 PNG 를 못 넣음)는 이 반영으로 풀렸다 — 그 문서에 후속 한 줄을 달았다.

## sdd-uml 구성

| 자리 | 내용 | 프로젝트 설치 |
|---|---|---|
| `SKILL.md`, `references/` | 작업 표, 규격(spec)·모델·작업 순서(workflow)·프로파일 | 스킬 |
| `backends/plantuml/` | 그리기 엔진: 고정 jar(1.2022.12, SHA-256 대조)·jar 내장 dot 2.44.1 고정·글꼴 확인, 문법 오류 그림 거절, SVG 로 연결선 겹침(L-1·L-2)·가장 작은 글자(G-4) — SDD 밖에서도 쓸 수 있다 | `tools/plantuml/` (jar 는 여기에만) |
| `runtime/` | `sdd_uml.py`(gen·lint·render·check·build·all·doctor), 시험, 샘플 MHS | `tools/sdd-uml/` |
| `templates/sdd-v1/` | 기본 프로파일: 장 제목·설계 제한사항 행·글꼴·그림 크기·doc-writer 템플릿(technical-report)·PlantUML 스타일·견본 | `document_templates/sdd-v1/` |

- 코드에 박혀 있던 서식 값(4·5장 제목 나무, 제한사항 6행, 맑은 고딕, 본문 150×235mm·8pt, doc-writer 템플릿·표 서식·표지 글자·키)을
  프로파일로 뺐다. 다른 양식은 `extends: "sdd-v1"` 프로젝트 프로파일로 바꾼다([profiles.md](../skills/office_document_pipeline/sdd-uml/references/profiles.md)).
- 프로파일 찾기: `--profile` → 모델 `"profile"` → `sdd-v1`. id 는 프로젝트 `document_templates/<id>` 먼저, 없으면 스킬 `templates/<id>`.
- 장 제목 수 한계: 4장 3줄·5장 2줄(한/글 개요 7 수준 — CSU 아래 그림·함수 제목까지).
- 기본 프로파일의 문서 템플릿은 키가 없는 technical-report 라 표지 키를 넣지 않는다(`doc_writer.keys`). 모델 `doc` 의 남는 칸은 보고 `build.doc_keys_unused`.

## 설치 등록

- `pipelines.json`: 분류 office_document_pipeline 에 sdd-uml, 새 파이프라인 `sdd-uml`(sdd-uml + doc-writer), 스킬 사본 제외 `runtime`·
  `backends/plantuml/vendor`(10MB jar 를 스킬마다 싣지 않음), 프로젝트 리소스 3개(위 표), 필수 파일.
- 활성 스킬 37개. README·스킬 목록·템플릿 목록·분류 README 갱신. 설치기 코드는 바꾸지 않았다.

```powershell
python scripts/install_skills.py --pipeline sdd-uml --project-root <프로젝트_경로> --dry-run
python scripts/install_skills.py --pipeline sdd-uml --project-root <프로젝트_경로>
```

## 검증

| 확인 | 결과 |
|---|---|
| sdd-uml runtime 시험(독립 검토 회귀 포함 + 프로파일 시험) | 79 OK (컨테이너 Python 3.13, java·PlantUML, 대체 글꼴) |
| plantuml backend 시험(겹침 양성·음성, jar 지문, 그리기·문법 오류 거절, doctor) | 20 OK |
| 옛 단일 폴더판과 대조(같은 샘플) | PNG 4장 바이트 같음, 명세 본문 같음(머리 줄·제목 줄·범위 문장만 설계대로 다름) |
| 설치(`--pipeline sdd-uml`, 빈 프로젝트) → 샘플 `all` → doc-writer `fake_write` | all_ok true (기본 프로파일·technical-report) |
| 설치본 시험(장치 VM Python 3.10, 검토 반영 전) | runtime 73·backend 20 OK |
| doc-writer runtime·hwp backend·office-drm-bridge·설치기 시험 | 217·140·138·30 OK |

독립 검토 1회(맥락 없는 하위 에이전트, 9건)를 반영했다: 프로젝트 프로파일의 표지 키 누락(High — `doc_writer.keys`), 프로파일이 가리키는
문서 템플릿이 프로젝트에 없을 때 build·doctor 끝 코드 2, 스타일의 `skinparam dpi`·`defaultFontName` 과 프로파일 값 대조, 프로파일 칸 검사
보강(모르는 figure 칸·글자를 목록으로·제목 글의 `[ ] | { } #`·줄바꿈·front 값·파일마다 id·상대 경로), `extends` 경로를 그 프로파일 폴더
기준으로, 사용자 글꼴 폴더, 문서 정리. 회귀 시험은 runtime `TestProfile`.

실제 Windows(맑은 고딕·jar 내장 dot) 그리기와 한/글 쓰기는 이번 구조로 아직 돌리지 않았다 — 같은 코드의 옛 판은 drmHWP 에서 10-27 18:36
통과했다. 첫 사용 프로젝트에서 doctor·샘플·가짜 쓰기·실제 쓰기를 돌려 확인한다.

**Windows 실측(10-27 20:02, drmHWP):** 이 구조로 샘플을 맑은 고딕·jar 내장 dot 2.44.1 로 그려 한/글 쓰기까지 통과(보고 OK, 캡션 23 어긋남 0).
같은 날~10-29 drmHWP 의 MHS 9 CSU 작성(그림 36·표 130)도 통과했다.

## 2026-10-29 후속 — 스킬 안 작성기·자동 고침 위험

- doc-writer 가 스킬 안 `runtime/`(프로젝트 `.claude/skills/doc-writer/runtime`)에서 돌게 바뀐 데 맞춰, sdd-uml 의 프로젝트 루트 찾기가
  `tools/doc-writer/write_doc.py` 와 `.claude|.agents|.codex/skills/doc-writer/runtime/write_doc.py` 를 모두 받는다. 작업 순서의 한/글 명령도 스킬 경로로.
- build 가 한/글 자동 고침 위험 꼴을 `[자동 고침 위험]`·보고 `build.autocorrect_risk` 로 알린다(`--strict` 면 끝 코드 1) — drmHWP MHS 실측에서
  쓰기 뒤 대조를 실패시킨 꼴: 문단·칸 끝 곧은 따옴표, 날짜 `YYYY-MM-DD`, `--`, 표 칸 끝 ` -1)`·` -E /경로`. 성공한 MHS 명세 0곳·실패한 진단 명세 6곳으로 대조했다.
- Windows 맑은 고딕은 클래스 상자가 대체 글꼴보다 높아 높이가 꽉 찬 그림이 약 8% 작게 나온다(G-4) — 작업 순서에 적었다.
- 시험 82 OK(컨테이너). 팀 배포 키트(설치본 + 공통 템플릿 프로파일 + kit bat + 매뉴얼)는 drmHWP `tools/sdd-kit/build_kit.py` 가 이 라이브러리에서 만든다.

## 2026-10-29 후속 2 — 배치 없이 브리지 워커로

- **sdd-uml 스킬 하나로 돈다**: `skill_install_excludes` 를 비우고 sdd-uml 의 프로젝트 리소스(`tools/sdd-uml`·`tools/plantuml`·`document_templates/sdd-v1`)를
  뺐다 — 작성기(`runtime/`)·그리기 엔진·고정 jar·프로파일이 모두 `.claude/skills/sdd-uml/` 에 설치된다. 파이프라인 `sdd-uml` = sdd-uml·doc-writer·office-drm-bridge.
- **office-drm-bridge v1.4 — 연산 `sdd`**: path = `output_docs`·`review_docs` 아래 sdd-uml 모델(`model.json`), `step` all(gen·lint·render·check·build,
  `--strict-text`)·doctor, `profile`·`out`(명세 `<이름>_spec.md` — 없거나 sdd 가 만든 것만 다시 씀)·`relayout`. 워커 환경에 `SDD_UML_FONT`·`GRAPHVIZ_DOT`
  가 있으면 거절(팀 고정 그림이 아니다). 결과 그림·명세·보고는 모델 폴더(설계 내용), 끝 코드 뜻은 sdd 의 것. 그다음 `write` 로 한/글.
- **도구 지문은 스킬별**: `insert_pin.json` 에 sdd-uml(작성기·PlantUML backend)도 싣고, 연산마다 그 스킬의 지문만 본다.
- sdd_uml.py: `--strict-text`(자동 고침 위험만 끝 코드 1), doctor 가 모델 폴더에서 프로젝트를 찾는다(워커 현재 폴더와 무관).
- 시험: 브리지 시험에 sdd 정상·거절·환경 변수·스킬별 지문·실제 인자 꼴 대조, 설치기 시험(스킬 하나로 설치), sdd-uml 83. 키트(설치본 zip)를 풀어
  워커 `handle_request` 로 sdd all → 다시 그리기 → write(가짜 쓰기 관문 통과, Linux 라 COM 없음 끝 코드 6) 배관을 확인했다. Windows 실측은 팀 첫 사용에서.

## 2026-10-29 후속 3 — 문서 작업은 브리지 워커가 기본

- doc-writer·sdd-uml·office-drm-bridge 지침: 문서 작업(판독·채우기·치환·새 문서 쓰기·끼워 넣기·그림·SDD 그리기)은 Windows 세션에서도
  브리지 워커 요청이 기본이다. 작성기·backend·`sdd_uml.py` 직접 실행은 스킬 자체를 고치거나 시험할 때(PoC·단위 시험·가짜 쓰기·지문 다시
  기록)와 사용자가 직접 실행을 지시했을 때만. 바꾼 곳: 세 스킬 SKILL.md, doc-writer `references/spec.md`·`hwp.md`, sdd-uml
  `references/workflow.md`(1-B 를 기본 경로로). 지문 대상 폴더(runtime·backend scripts)는 바꾸지 않아 `insert_pin.json` 그대로.
- 브리지 시험 169·설치기 시험 OK(장치 Python 3.10 — `scripts/tests/test_project_template.py` 13 오류는 3.11 의 `enterContext` 로 이 변경과 무관).

## 2026-10-30 후속 4 — 공통 템플릿 쪽 배치(doc-writer layout)

- doc-writer 작성기에 쪽 배치 `layout`(프로파일·명세 json, 기본 꺼짐): `section_gap`(내용 있는 절 뒤 제목 앞 빈 줄)·`table_float`(표 글자처럼 끔·
  자리 차지·문단 기준 가운데·셀 단위로 나눔·제목 줄 반복)·`table_header_row`(1행 제목 셀)·`table_caption_required`(모든 표 캡션)·
  `figure_heading_keep`(그림 바로 앞 제목 '다음 문단과 함께'). 명세에 profile 이 없으면 템플릿 해시로 고른 프로파일이 스타일과 layout 을 함께 정한다.
  쓴 뒤 빈 줄 자리·표 속성·제목 문단 모양을 HWPML 로 대조한다. 근거: drmHWP 실측 PoC 29·30(P-066·P-068 — 글자처럼 취급한 표는 쪽에서 안 나뉨,
  235mm 그림 캡션이 꼬리말로 넘침).
- 브리지 지문 다시 기록(doc-writer/runtime a68235add28eeb80). 시험: doc-writer runtime 239(컨테이너 3.13)·hwp 140·브리지 OK, TestLayout 17.
  가짜 쓰기(drmHWP 공통 템플릿·drmhwp-common): SUM 빈 줄 63·표 15, MHS 빈 줄 180·제목 붙이기 33·표 130 — 배치·표 서식 대조 0.
- 공통 템플릿을 쓰는 SDD 프로파일(프로젝트 쪽 sdd-v1-drmhwp·키트 sdd-v1-common)은 그림 높이 상한 215mm. 대가: 세로가 꽉 찬 그림이 약 8.5% 작아져
  G-4(8pt) 아래로 갈 수 있다(MHS 6장) — 기준 조정 또는 나누기는 사용자 결정 대기.

