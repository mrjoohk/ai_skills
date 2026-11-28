# 설계 모델(model.json) — 입력에서 뽑는 법과 칸 정의

모델은 **사용자가 준 소스코드·분석 문서에서 읽은 사실만** 담는 한 장의 JSON 이다(규격 결정 3·4). 클래스 다이어그램 두 종류와
5장 표는 모두 이 모델에서 기계적으로 만들어지므로, 이름이 어긋날 수 없다(규칙 R-2·R-3). 액티비티·시퀀스는 사람이(또는
에이전트가) `.puml` 로 쓰고, `check` 가 모델과 대조한다(R-1·R-4).

작업 폴더(예 `output_docs/SDD/<CSCI약어>/`)는 프로젝트(doc-writer 작성기 `.claude/skills/doc-writer/runtime/write_doc.py` 또는 예전 `tools/doc-writer/write_doc.py` 가 있는 저장소) 안에 둔다 — doc-writer 가
저장소 안 상대 경로만 받는다. 모델의 `"profile"`(선택)에 프로파일 id 를 적으면 `--profile` 없이 그 서식을 쓴다(없으면 `sdd-v1`).

```
output_docs/SDD/<CSCI약어>/
  model.json                 ← 이 문서의 꼴(시작점 document_templates/<프로파일>/model_template.json)
  uml/  <설계식별자>_ACT.puml · _SEQ.puml (손으로)   _CLS.puml · D-<CSCI>-<CSC>_CLS_DETAIL.puml (gen)
        sdd_style.puml (gen 이 복사 — 고치지 않는다)
  img/  같은 이름의 .png(문서용 200 dpi) · .svg(겹침 검사용)
  <CSCI약어>_SDD45_spec.md   ← build (doc-writer 명세)
  <CSCI약어>_SDD45.hwpx      ← doc-writer write_doc.py (Windows 한/글)
  sdd_uml_report.json        ← 마지막 실행 결과(needs = 작성 필요 목록)
```

## 1. 입력에서 무엇을 어디로 옮기나

| 모델 칸 | 소스코드에서 | 분석 문서에서 | 둘 다 없으면 |
|---|---|---|---|
| `csci`·`cscs[].name/abbr`·`csus[].id/name` | — | CSCI 구성 표·설계식별자 표(SDD 4.1.2) | 사용자에게 묻는다(지어내지 않는다) |
| `startup`·`csc_links`·`interfaces` | 진입점(서비스·스크립트)·스레드/스케줄러 호출·소켓 주소/포트·주기 상수 | ICD·운용 절차 | 칸을 비운다 — 실행 개념도가 작성 필요로 남는다 |
| `csus[].summary`·`inputs`·`outputs`·`trigger` | 진입 함수·스레드/타이머·소켓/IPC 호출 | 기능 설명·ICD | 빈 칸 → '작성 필요' |
| `requirements` | — | SRS 추적표 | 빈 칸 → '작성 필요' |
| `classes[]`(이름·kind·source) | 클래스/구조체/열거형 선언(C 는 파일 단위 모듈을 클래스로, 전역 함수는 그 모듈의 연산) | 클래스 목록 | — |
| `classes[].csu` | — | CSU 별 담당 기능 | 사용자에게 묻는다 |
| `attributes[]` | 멤버 변수(형·가시성) — 설명은 주석 | 변수 설명 | `desc` 빈 칸 → '작성 필요' |
| `operations[]` | 선언부의 이름·인자(이름·형)·반환형·가시성 — **소스 글자 그대로** | 기능 | `desc` 빈 칸 → '작성 필요' |
| `operations[].detail.caller` | 호출하는 함수(호출 그래프). 여럿이면 쉼표 | — | '작성 필요' (스케줄러·콜백이면 그렇게 적는다) |
| `detail.steps` | 함수 본문의 처리 순서를 `1) …` 단계로(조건·반복은 문장 안에). 코드를 그대로 베끼지 않는다 | 처리 설명 | '작성 필요' |
| `detail.errors` | 반환 코드·예외·로그 | — | '작성 필요' |
| `relations[]` | 멤버 형(합성·집약)·상속·인자/지역 변수 형(의존) | — | — |
| `constraints` | 주기·타임아웃·버퍼 크기 상수 | 성능·메모리 요구 | 행마다 '작성 필요' |
| `diagram_text` | — | — | 그림을 그린 뒤 사람이 쓴다(흐름 요약·예외 흐름·시퀀스 번호 인용) |

- **지어내지 않는다.** 입력에 없으면 칸을 비운다(`""` 또는 생략, `"TBD"` 도 빈 칸으로 본다). 작성기가 '작성 필요'로 표시하고
  `sdd_uml_report.json` 의 `needs` 에 모은다. 사용자에게 그 목록을 보고한다.
- 이름은 소스 글자 그대로(대소문자·밑줄). 소스와 분석 문서가 다르면 소스를 따르고 다른 점을 보고한다.
- 사급·재사용 CSU 는 `"supplied": "<제공처>"` — 설계 제한사항 행이 '사급제공(…) — 제한사항은 제공 문서 참조' 가 된다.

## 2. 칸 정의

| 칸 | 꼴 | 검사 |
|---|---|---|
| `schema` | `"sdd-uml/1"` | 다르면 끝 코드 2 |
| `csci` | `{"name", "abbr"}` | 필수 |
| `sources` | 입력 경로 목록 | 명세 머리에 적힌다 |
| `doc` | 표지 `{{키}}` 값(과제명·작성자·문서번호·버전 …) — 프로파일 `doc_writer.keys` 에 있는 칸만 넣는다. 비우면 빈 글자(문서명·문서영문명은 프로파일 값) | 목록에 없는 칸은 보고 `build.doc_keys_unused`(기본 sdd-v1 의 technical-report 템플릿은 키가 없다) |
| `cscs[].name` | 'CSC' 를 붙이지 않은 이름 | 필수 |
| `cscs[].abbr` | 식별자의 CSC 약어 | 식별자와 같아야(I-1) |
| `cscs[].detail_split` | `[[CSU id, …], …]` — 상세 클래스 그림을 나눌 때(D-3) | 없으면 한 장 |
| `csus[].id` | `D-<CSCI>-<CSC>-SFR-nnn` | 꼴·유일·약어 일치(I-1) |
| `csus[].name` | 'CSU' 를 붙이지 않은 이름 | 유일 |
| `csus[].neighbors` | 이 CSU 클래스 그림에 연산만 보일 이웃 클래스 이름(C-1) | 모델 클래스 또는 `external_classes` |
| `csus[].diagram_text` | `{"act", "seq", "cls"}` 그림 아래 설명 문단 | 빈 칸은 작성 필요 |
| `csus[].constraints` | 프로파일 `constraint_rows` 이름을 키로(sdd-v1 은 6행) — 값은 글 또는 글 목록(○ 줄) | 빈 행은 작성 필요 |
| `classes[].kind` | `class`·`struct`·`enum`·`interface`·`abstract` | |
| `classes[].source` | 그 클래스의 소스 파일(함수 내역 소스파일명 기본값) | |
| `classes[].desc` | 클래스 설명 — enum 은 5장 표 '기능' 칸 | enum 이면 빈 칸은 작성 필요 |
| `classes[].values` | enum 값 목록 — enum 에는 attributes·operations 를 쓰지 않는다 | 쓰면 오류 |
| `attributes[]` | `{"vis": "+|-|#", "name", "type", "desc"}` | |
| `operations[]` | `{"vis", "name", "params": [{"name","type","desc"}], "ret", "desc", "detail"}` | 같은 클래스 안 같은 서명 둘 = 오류 |
| `detail` | `{"caller", "source_file", "inputs"(없으면 params 로), "outputs", "steps", "errors", "algorithm"}` | 빈 칸 작성 필요 |
| `relations[]` | `{"from","to","type","label","from_mult","to_mult"}` — type: association·bidirectional·aggregation·composition·dependency·generalization·realization (합성·집약은 from = 전체) | 양 끝이 모델 클래스 |
| `external_classes[]` | 다른 CSC·CSCI 의 클래스(이웃·시퀀스 상대로 쓸 때) `{"name","owner","operations": [{"name", …}]}` — operations 는 위와 같은 {…} | |
| `startup` | `{"power", "csc", "label"}` — 이 CSCI 의 전원·기동(예 `호스트 컴퓨터 전원 인가`, 처음 구동되는 CSC 약어, `systemd 기동`) — 실행 개념도(E-1) | csc = CSC 약어 |
| `csc_links[]` | `{"from", "to", "label", "both", "data"}` — CSC 간 연동(호출·구동·명령, `label` = 무엇\n주기·방식, 줄바꿈 가능). `both` 양방향, `data` 자료만 오감(공유메모리 등 — SW 구성 그림에만) | from·to = 서로 다른 CSC 약어 |
| `interfaces[]` | `{"sw", "csc", "dir", "port", "data", "rate"}` — 다른 SW 와의 인터페이스: 상대 SW 식별자, 이 CSCI 쪽 CSC, `in`(받음)·`out`(보냄)·`both`, `port`(예 `UDP 40101` — **상대 모델과 같은 글자**로 적어야 취합 때 짝이 된다), 자료, 주기 | sw = 프로파일 `sw_ids` 또는 `external_sw`, 이 CSCI 가 아님 |
| `external_sw[]` | `{"id", "name"}` — 프로파일 `sw_ids` 에 없는 과제 밖 장치·SW(예 `CLIO`·`FLIGHTLAB`) | id 영문 대문자·숫자·_ · 겹치지 않음 |
| `csci_diagrams` | `["act", "seq"]` 중 고른 목록 — CSCI 단위 손 그림 `uml/D-<CSCI>_ACT.puml`(CSC 사이 액티비티)·`D-<CSCI>_SEQ.puml`(CSC·다른 SW 사이 시퀀스)을 기대한다(없으면 작성 필요). build 는 SW 구성 그림 뒤에 넣는다(P-172) | 겹치지 않음 |
| `csci_text` | `{"struct", "exec", "act", "seq"}` — SW 구성·실행 개념도·CSCI 액티비티·시퀀스 아래 설명 문단 | 빈 칸은 작성 필요 |
| (`uml/layout.json`) | `render` 가 고른 클래스 그림 배치(`linetype`·`direction`) — 모델 밖 파일, 손대지 않는다(다시 고르려면 `render --relayout`) | |

- 글자 제한: 이름(CSCI·CSC·CSU)에는 `[ ] | { } #`·줄바꿈을 쓰지 않는다(제목·캡션 문법). 어느 글자 값에도 `{{`·`}}` 를 쓰지 않는다(작성기의 키·인용 문법).
  문단 글의 줄바꿈은 빈칸으로, 표 칸의 `|` 는 `｜`(전각)로, 줄 머리의 `# - * > ! |`·'표:' 는 전각으로 바뀐다(작성기 줄 문법과 부딪히지 않게).
