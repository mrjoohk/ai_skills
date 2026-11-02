# icd-writer 스킬 추가·office-drm-bridge v1.6 — 2026-11-02

## 계기

drmHWP 저장소(P-091~P-098)에서 ICD 작성 규격 v0.4 와 그림 도구(`output_docs/ICD/template/tools/icd_render_check.py`·`struct2icd.py`)를 만들었다.
ICD 는 장비마다 팀이 나눠 쓰고 나중에 취합하므로 팀 배포 키트가 필요했고, 사용자는 SDD 4·5장 키트와 같은 꼴(Claude + 브리지 워커, 그림도
워커로)을 골랐다. 그림 도구를 sdd-uml 처럼 스킬 정본으로 옮기고 브리지에 그림 연산을 더했다. 다른 세션의 커밋하지 않은 변경은 그대로
두었다(커밋하지 않음).

## icd-writer (새 스킬, 분류 office_document_pipeline)

| 자리 | 내용 |
|---|---|
| `SKILL.md`, `references/workflow.md` | 작업 표·순서(작업 폴더, 그림 원본, 브리지 `icd`·`write`, 크기 표기, 데이터 요소 표, 분담 작성·취합, 끝 코드·문제 해결). 규격·템플릿 명세·기준 대응표는 프로젝트에 둔다 |
| `runtime/icd_render_check.py` | drmHWP 도구를 스킬 배치로: 그리기 엔진·lint 는 같은 skills 폴더의 sdd-uml(없으면 위 폴더의 `.claude`·`.agents`·`.codex/skills/sdd-uml`), 배포본 스타일·견본은 `templates/icd-v1/uml`, 작업 프로젝트는 `--project-root`/`AI_PROJECT_ROOT`/uml 폴더에서 위로(sdd-uml `find_repo_root`), 그림 프로파일 기본 = 프로젝트 `document_templates` 의 `sdd-v1-common`·`sdd-v1-drmhwp`(있는 것) → `sdd-v1`. `--summary`(그림마다 한 줄 + 끝 요약), 보고는 끝 코드와 상관없이 쓴다. 끝 코드 2(폴더 없음)를 더했다 |
| 같은 도구 — 그리기 전 차단 | 첫 줄 `@startuml <파일 이름>`·둘째 줄 `!include icd_style.puml`·끝 줄 `@enduml` 꼴이 틀렸거나, 둘째 줄 말고 전처리 지시(`!…`)·전처리 함수(`%getenv`·`%load_json` 등 — 주석 안도)·`<img …>`·줄 끝 `\` 이음·보이지 않는 글자(폭 없는 공백·방향 제어·BOM)가 있으면 그리지 않는다(G-1·G-2). PlantUML 은 이것들로 파일·환경 변수·네트워크를 읽어 그림에 실을 수 있고, 워커는 사용자 PC 에서 원격 요청으로 돈다. 꼴이 틀린 파일은 규칙 검사도 하지 않는다(남의 글을 위반 글로 되풀이하지 않게) |
| 같은 도구 — 링크·덮어쓰기 | 원본 폴더·그림 폴더·보고·그림 원본·스타일 사본이 심볼릭 링크·연결 지점(junction)·하드 링크면 읽거나 쓰지 않는다(브리지 검사 뒤 바꿔치기 대비). 지난 그림을 못 지우면 새 그림으로 덮어쓰지 않는다. 배포본 스타일 지문이 다르면 그리지 않는다(끝 코드 3) |
| `runtime/icd_spec_sizes.py` (새) | 내용 명세 그림 줄의 `"가로x세로"` 를 그림 보고 size_mm 과 대조, `--write` 로 고침(BOM·줄 끝·코드 울타리 ```·~~~ 유지, 줄은 `\n` 으로만 나눔). 보고에 없는 ICD 그림·위반 그림·넣지 않은 그림·다른 폴더의 그림 파일·초안 보고를 알린다 |
| `runtime/struct2icd.py` | drmHWP 것 그대로(사용법 경로만) — gcc DWARF 로 구조체 오프셋·크기 |
| `templates/icd-v1/uml/` | 공통 스타일 `icd_style.puml`(머리 주석의 옛 판·'패킷' 글자를 고침 → 지문 `9f9e3fff…`), 견본 `IFC_CTX`·`IFC_NET`·`IFC_SEQ`·`IFC_STATE` |
| `runtime/tests/test_icd_writer.py` | 20개: 스타일 지문, 이름·번호 규칙, 견본 lint 0, 차단(getenv·load_json·define·include·img·꼴·줄 끝 `\` 로 나눈 함수·img·BOM·폭 없는 공백·주석 안 함수), 검토 실증 그림(값이 보고·출력·그림에 없음), 링크(심볼릭·하드)를 읽거나 따라 쓰지 않음, 그림 폴더 링크 거절, 배포본 스타일 지문이 다르면 멈춤, 꼴이 아닌 파일은 글을 되풀이하지 않음, PKT·차단 그림은 그리지 않음(java 없이), 공통 프로파일 우선, 스타일 바뀜 위반, 폴더 없음 2, java 가 있으면 견본 4장 초안 그리기, 크기 표기(보고만·고치기·문제 5종·보고 아님), struct2icd(gcc 가 있으면) |

## office-drm-bridge v1.6 — 연산 `icd`

| 항목 | 내용 |
|---|---|
| 입력 | `path` = `output_docs/`·`review_docs/` 아래 그림 원본 폴더(이름 `uml`, 링크 없음 — 심볼릭·연결 지점·하드 링크, `.puml` 1~400개). 인자 `templates`(견본 검사), `profile`(프로파일 id). 초안(`--draft`)은 열지 않는다 |
| 실행 | `icd-writer/runtime/icd_render_check.py <uml> --out=<옆 img> --report=<옆 icd_render_report.json> --summary [--templates] [--profile=] --project-root=` · 1800초 |
| 출력 | 보고·`uml/icd_style.puml`(복사했으면)·`img/` 파일 목록과 해시. 보고는 없거나 그 도구가 만든 것(`"tool": "icd_render_check"`)일 때만 다시 쓴다. `img` 자리에 폴더가 아닌 것이 있으면 거절 |
| 지문 | `insert_pin.json` 에 `icd-writer/runtime` 을 더했다. `icd` 는 그것과 sdd-uml 두 폴더를 함께 본다(icd 도구가 sdd-uml 엔진·lint 를 불러 씀). icd-writer 만 바뀌면 `icd` 만 거절 |
| 환경 | `SDD_UML_FONT`·`GRAPHVIZ_DOT` 이 있으면 거절(sdd 와 같은 팀 고정 그림) |
| 결과 | `exit_meaning`(ICD_EXIT 0·1·2·3), `stdout_tail` 마지막 60줄, `uml_sha`(그림 원본 묶음 지문 — `src_sha256` 대신) |
| 그 밖 | 워커 시작 줄 `icd(icd-writer) 있음 · 지문 같음`, 클라이언트 도움말, `SKILL.md`·`references/deployment.md`·`session_environment.md` |

시험(`office-drm-bridge/tests`) 18개 추가: 명령줄·출력·꼬리, 인자·다시 그리기(남의 보고는 거절), 워커 경유, 끝 코드 뜻, 거절 13종(위치·폴더
이름·빈 폴더·파일·없는 폴더·저장소 밖·profile·draft·templates 꼴·한/글 경로·img 자리·그림 수·링크), 환경 변수, 지문(icd·sdd 엔진·백엔드,
icd 만 바뀌면 sdd 는 돈다, 지문에 없으면 거절), 도구·엔진 없음, 거절 때 실행기 안 부름, 실제 도구 인자 꼴. 하드 링크(uml 파일·보고 자리) 거절. 변이 4개(M30 폴더 검사 끄기·
M31 엔진 지문 빼기·M32 꼬리 거르기 끄기·M33 하드 링크 검사를 심볼릭 링크 검사로 되돌리기 — 각각 대응 시험이 실패).

## 설치 등록

- `pipelines.json`: 분류 office_document_pipeline 에 icd-writer, 새 파이프라인 `icd`(icd-writer·sdd-uml·doc-writer·office-drm-bridge), 필수 파일 9개.
- 활성 스킬 38개. README·스킬 목록(icd-writer 줄, office-drm-bridge 설명, 리소스 파일 수를 실제 수로 — doc-writer 73·office-drm-bridge 11, v1.5
  render 때 늘어난 것)·템플릿 목록(icd-v1)·분류 README. 설치 시험: 스킬 수 38, `--pipeline icd` 설치본에서 도구가 형제 sdd-uml 을 찾는지.

```powershell
python scripts/install_skills.py --pipeline icd --project-root <프로젝트_경로>
```

## 검증

| 검사 | 결과 |
|---|---|
| icd-writer `runtime/tests` | Python 3.13(Linux, java 21)·3.10(Linux) 20 통과. 변이 9개(차단 끄기·코드 블록 무시·프로파일 순서 끄기·함수 검사 끄기·줄 끝 `\` 검사 끄기·링크 검사 끄기·꼴 문턱 끄기·배포본 스타일 멈춤 끄기·보이지 않는 글자 검사 끄기)마다 대응 시험 실패 확인 |
| office-drm-bridge `tests` | 3.10·3.13 모두 208 통과(190 → 208), 실행 bat 시험을 더해 209(아래) |
| 설치 계약 `scripts/tests` | 3.13 59 통과(3 건너뜀). 3.10 은 기존 `enterContext`(3.11+) 오류만 — 이번 변경과 무관, 새 시험은 통과 |
| sdd-uml runtime·backend, doc-writer runtime·hwp | 3.13 89·20·251·150 통과(바꾸지 않음 — 회귀 확인) |
| 독립 검토(서브에이전트) | HIGH 1: 줄 끝 `\` 로 `%getenv(`·`<img` 를 두 줄로 나누면 차단을 지나 PlantUML 이 이어 붙여 실행 — 환경 변수 값이 SVG 에 실린 것을 실증 → 막음(위 표). MEDIUM 2: 검사·실행 사이 링크 바꿔치기(도구가 실행 때 다시 보게 함), 그 시험 없음(더함). LOW: 배포본 스타일 지문이 달라도 그림(멈추게 함), `icd_spec_sizes` 울타리·줄 나누기(고침), jar 는 지문(insert_pin)에 없고 `SDD_UML_JAR`·`SDD_UML_UNPINNED` 는 워커 환경 차단 목록에 없다(남김 — 아래). 명령줄 주입·지문 범위·경로 가두기·다른 줄 끝 문자·홀로 쓴 함수 꼴은 문제 없음 |
| 실제 워커(Windows) | drmHWP 배포(`tools/test_hwpx/33.deploy_icd_writer.bat` — sdd-uml 차단 전 판) 뒤 워커 v1.6 의 `icd` 로 템플릿 견본 4개(`templates: true`)·MHS 견본 9개를 그림 — 위반 0, 환경 Java 17.0.20.1·jar `9014a0fb…`·PlantUML 1.2022.12·dot 2.44.1. 같은 워커의 `write` 로 ICD 템플릿 한/글을 다시 씀. bat 33 을 다시 돌린 뒤(배포본 = 라이브러리) MHS 견본 사본 `icd` 9개 통과 — 그림 18개(PNG·SVG)가 앞 그림과 바이트까지 같다. 스킬 견본 `sdd`(all) 통과. `%getenv("OS")` 를 넣은 시퀀스는 lint G-2 로 그리기 전에 멈추고, lint 를 거치지 않는 `merge`(CSCI 이름에 같은 글)는 엔진 `render_one` 이 그리지 않는다 — 어느 산출물에도 그 값(`Windows_NT`)이 없다 |
| 워커 실행 bat | `run_bridge_worker.bat` 를 켤 때 `'idge_worker.bat' is not recognized …` 한 줄이 나왔다 — UTF-8 한글 주석을 `chcp 65001` 앞에서 읽어 cmd 가 다음 줄 자리를 잘못 세고 주석 조각을 명령으로 실행했다(없는 명령이라 해는 없었다). bat 을 ASCII 로 바꾸고 `chcp` 를 `@echo off` 바로 다음에 둠(명령 줄은 그대로). 시험 `test_launcher_is_ascii_and_switches_code_page_first` 를 더함(브리지 209, 3.10·3.13) — 옛 bat·chcp 를 주석 뒤로 미룬 변이에서 실패 확인. Windows 에서 그 줄이 사라지는지는 다음 배포 뒤 워커를 켤 때 본다 |
| SDD 키트(icd-writer 없는 설치) | 브리지 `TestShippedPin` 이 라이브러리 지문 전체가 설치된 도구 지문과 같다고 보아, icd-writer 를 설치하지 않는 SDD 키트에서 실패했다(연산마다 하는 지문 검사 `check_tool` 은 요청한 스킬의 키만 보므로 동작은 같았다). 설치된 도구 폴더의 키만 비교하고 그 키가 지문에 모두 있는지 보도록 고침 — SDD·ICD 키트 사본에서 3.10·3.13 208 통과, 지문 한 자리 바꾸기·설치 도구 키 지우기 변이에서 실패 확인. 지문 값은 그대로 |

## 한계·후속

- (해결 — 같은 날 사용자 승인) sdd-uml lint 는 `!define`·`!function`·`!procedure`·`!import`·`!theme`·`<img>`·`!include` 두 개 이상은 막았지만
  전처리 함수(`%getenv(…)` 등)와 `!$변수`·`!if`·`!log`·줄 끝 `\` 이음은 막지 않아, 손으로 쓴 액티비티·시퀀스나 모델 글(생성 그림)에
  `%getenv("…")` 가 있으면 워커 환경 변수 값이 그림에 실릴 수 있었다. 그리기 엔진 `plantuml_backend.render_one` 에 같은 그리기 전 차단
  (`unsafe_text` — 작업 폴더의 `<이름>_style.puml` 하나를 include 하는 줄만 허용)을 넣어 sdd(손·생성 그림)·merge·icd·backend 명령줄이 모두
  거치게 했고, sdd lint(`lint_file`)도 같은 검사를 G-2 로 java 없이 먼저 알린다. 규격 G-2·엔진 문서(env.md)·SKILL.md 에 한 줄씩. 시험: backend
  20 → 23(차단 꼴 8종·작업 폴더 스타일만 허용·java 를 부르기 전에 거절), sdd runtime 89 → 91(lint 4종·샘플 깨끗) — 3.10·3.13 통과, 두 차단을 끄면
  대응 시험이 실패한다. drmHWP 의 기존 그림 원본 165개(SDD·ICD)는 걸리는 것이 없다. SDD-UML 규격 판(v1.0)은 그대로 두었다(그림 모양 규칙은
  바뀌지 않았다).
- ICD 규격(장 구성·표·CR·SA)은 프로젝트 문서다. 도구는 그림 규칙(F·G·L)과 그림 안 식별자 꼴만 본다.
- 브리지 v1.6 에는 v1.5 의 `render`(다른 세션, 커밋하지 않음)가 함께 들어 있다 — 배포하면 둘 다 간다.
- PlantUML jar 는 브리지 지문이 아니라 `plantuml_backend.JAR_SHA256` 대조로만 지킨다. 워커 PC 에 `SDD_UML_JAR`·`SDD_UML_UNPINNED` 가 있으면 다른 jar 로 그릴 수
  있다(사용자 PC 설정이라 원격 요청으로는 바꿀 수 없다). 워커 환경 차단 목록(`SDD_ENV_BLOCK`)에 넣을지는 sdd 와 함께 정한다.
- 도구의 실행 때 링크 검사와 읽기 사이에도 짧은 틈은 남는다(Python 표준 `open` 은 Windows 에서 링크를 따르지 않고 여는 방법을 주지 않는다). 심볼릭 링크·연결 지점은 Windows 에서
  권한이 필요하고, 하드 링크는 브리지·도구 모두 이름 수로 거절한다.
