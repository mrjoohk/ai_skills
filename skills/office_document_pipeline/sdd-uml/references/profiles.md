# 프로파일 — 규격은 하나, 서식은 프로파일

규칙(G·I·A·S·C·D·L·R, [spec.md](spec.md))은 도구 코드가 검사하고, **장 제목·행 이름·글꼴·크기·문서 템플릿** 같은 서식 값은
프로파일(`profile.json`)에 둔다. 팀·과제마다 다른 SDD 양식은 규칙을 고치지 않고 프로파일만 새로 둔다.

| 자리 | 라이브러리 | 프로젝트 설치 |
|---|---|---|
| 기본 프로파일 `sdd-v1` | `templates/sdd-v1/` | `document_templates/sdd-v1/` |
| 프로젝트 프로파일 | — | `document_templates/<id>/profile.json` |

찾는 차례: `--profile <id|경로>` → 모델의 `"profile"` → `sdd-v1`. id 는 `<프로젝트>/document_templates/<id>/profile.json`,
없으면 스킬 `templates/<id>/profile.json`. `.json` 으로 끝나면 경로(프로젝트 루트 기준)다.

## 칸

| 칸 | 뜻 | sdd-v1 값 |
|---|---|---|
| `extends` | 이어받을 프로파일 id·경로(경로는 이 profile.json 폴더 기준 먼저). 겹친 칸만 덮어쓴다 — 객체는 칸별로 합치고 목록·글자는 통째로 바꾼다. 그래서 이어받은 `front` 의 칸을 지우려면 그 칸을 `""` 로 덮는다 | — |
| `id`·`spec`·`doc_name`·`doc_name_en` | 프로파일 이름 · 따르는 규격 판 · 문서명(`{{문서명}}` 기본값 `<doc_name> — <CSCI명>`)·영문명(`{{문서영문명}}` 기본값) | `sdd-v1` · `SDD-UML v1.0` · 소프트웨어설계기술서(SDD) 4·5장 작성분 · Software Design Description |
| `style` | PlantUML 공통 스타일(gen 이 `uml/sdd_style.puml` 로 복사, lint G-1 이 대조) | `sdd_style.puml` |
| `act_template`·`seq_template`·`model_template` | 손으로 쓰는 그림 견본 · 모델 시작 파일 | `ACT.puml`·`SEQ.puml`·`model_template.json` |
| `font` | `{name, file}` — 스타일 안 글꼴 이름과 Windows `Fonts` 파일(doctor·render 가 확인) | Malgun Gothic · malgun.ttf |
| `figure` | `dpi`(스타일과 같게) · `body_w_mm`·`body_h_mm`(본문에 넣는 최대 크기) · `min_pt`(G-4) | 200 · 150 · 235 · 8 |
| `constraint_rows` | 설계 제한사항 표 행(모델 `constraints` 키도 이것만) | 6행 |
| `headings.first`·`scope` | 첫 장(문서 템플릿 첫 제목과 같아야 한다)·작성 범위 절 | 개요 · 작성 범위 |
| `headings.ch4` | 4장 제목 줄(1~3개, 수준 1부터). 그 아래 CSCI·CSC·CSU·그림 제목 | 구조설계 · 실행개념 · 구성단위별 실행개념 |
| `headings.ch5` | 5장 제목 줄(1~2개). 그 아래 CSCI·CSC·CSU·`csu5`·함수 제목 | 소프트웨어 형상항목 상세설계 |
| `headings.diagrams` | `{ACT, SEQ, CLS}` 그림 절 제목(캡션 = `<CSU명> CSU <제목>`) | 액티비티·시퀀스·클래스 다이어그램 |
| `headings.csu5` | 5장 CSU 아래 세 절 [설명, 제한사항, 함수설명] | CSU 설명 · 설계 제한사항 · 함수설명 |
| `system_name` | 체계 이름 — 실행 개념도 캡션 `<체계> 실행 개념도`·맨 위 `<체계> 전원 인가`(P-084) | 없음(`체계`) |
| `sw_ids` | 과제 SW 식별자 목록 `{식별자: 이름}` — 모델 `interfaces[].sw` 가 이 안(또는 모델 `external_sw`)에 있어야 한다. **팀 프로파일에 한 번** 적어 모든 팀원이 같은 이름을 쓰게 한다(취합 merge 가 이 이름으로 짝을 짓는다) | 없음 |
| `headings.exec` | 4장 실행 개념도 절 제목(마지막 `ch4` 제목의 앞 형제 — `ch4` 가 2개 이상일 때) | 없음(`실행 개념도`) |
| `doc_writer` | 명세 머리의 `template`·`profile`(doc-writer 프로파일, null 이면 안 넣음)·`table_style`·`front`, `keys`(문서 템플릿에 있는 `{{키}}` 이름 — 모델 `doc` 의 같은 칸 값을 넣고, 목록에 없는 `doc` 칸은 보고 `build.doc_keys_unused`) | technical-report · keys 없음 |

`id` 는 파일마다 적는다(이어받지 않는다). `figure.dpi`·`font.name` 은 `style` 파일의 `skinparam dpi`·`defaultFontName` 과 같아야 한다(크기·글자 셈과
대체 글꼴 바꾸기가 기댄다). `doc_writer.template`·`table_style` 은 프로젝트에 있어야 한다 — 없으면 `build`·`doctor` 가 끝 코드 2.
제목·행·문서명 글에는 `[ ] | { } #`·줄바꿈을 쓰지 않는다(캡션·표·제목 문법).

`ch4` 는 3개, `ch5` 는 2개까지다 — 한/글 개요는 7 수준이고 4장은 CSU 아래 그림 제목, 5장은 CSU 아래 함수 제목까지 내려간다.
경로 칸(`style` 등)은 그 칸을 적은 `profile.json` 폴더 기준이다. `doc_writer` 경로는 프로젝트 루트 기준이다.

## 프로젝트 프로파일 만들기

기존 문서 템플릿(예: 기관 공통 서식)으로 쓰려면 `sdd-v1` 을 이어받아 `doc_writer` 만 바꾼다.

```json
{
 "extends": "sdd-v1",
 "id": "sdd-v1-myproj",
 "doc_writer": {
  "template": "output_docs/templates/공통_기술문서_템플릿.hwpx",
  "profile": null,
  "table_style": "output_docs/templates/table_style.json",
  "keys": ["문서명", "문서영문명", "문서번호", "과제명", "버전", "작성기관", "작성자"],
  "front": {"V0.1": "Ver 1.0"}
 }
}
```

- `document_templates/sdd-v1-myproj/profile.json` 에 두고 모델에 `"profile": "sdd-v1-myproj"` 를 적거나 `--profile` 로 준다.
- 문서 템플릿의 첫 제목이 `headings.first` 와 같아야 한다(doc-writer 규칙). 다르면 `headings.first` 를 바꾼다.
- 장 구조가 다른 양식(예: 3·4장)이면 `headings.ch4`·`ch5` 를 바꾼다. 행 이름이 다르면 `constraint_rows` 를 바꾸고 모델 키도 맞춘다.
- `style`·`font`·`figure` 를 바꾸면 팀 전체 그림이 달라진다 — 바꾼 프로파일을 팀에 함께 배포하고 샘플을 다시 그려 대조한다.

검사: `python .claude\skills\sdd-uml\runtime\sdd_uml.py doctor --profile <id>`(또는 브리지 `sdd` step doctor` — 프로파일 칸이 틀리면 끝 코드 2.
