# 템플릿과 프로파일

프로젝트 지식과 서식을 분리한다. 문서명·기관·사람·장비·경로·기능 설명은 내용 명세에 둔다. 스타일명·목차·표 여백·페이지 설정은 선택한 템플릿과 프로파일에 둔다.

번들 `templates/technical-report/`는 A4 기술문서의 선택형 기본 서식이다. 기존 작성기와 호환되는 `COMSAF` 이름은 이 프로파일의 스타일명이며 모든 문서의 필수 규칙이 아니다. 스킬 안 `templates/`에서 바로 쓰이며, 프로젝트 `document_templates/<id>/`에 같은 ID가 있으면 그것이 먼저다.

- `profile.json`: heading·para·item·need·caption·th·td·anchor·figure 역할과 실제 스타일의 대응.
- `template.package.zip`, `template_xml/`: 자체 작성한 논리 HWPX 패키지와 XML 원본. 시스템이 `.hwpx`를 자동 보호하는 환경에서도 재사용할 수 있도록 ZIP 확장자로 배포한다.
- `table_style.json`: 표의 칸·문단·테두리·여백 서식의 정본. `body_styles.center/mixed`와 칸별 스타일도 이 파일에서 지정한다.
- `model.hwpml`: 가짜 COM 시험용 모형. 실제 문서가 아니다.

다른 서식을 쓸 때 폴더를 복사해 `profile.json`의 ID·스타일·템플릿을 변경하고 실제 서식 파일을 넣는다. 프로젝트 고유 템플릿(보호본 포함)의 가짜 쓰기 모형만 둘 때는 `document_templates/<id>/`에 `profile.json`(styles·`model_hwpml`·그 템플릿 파일의 `template_sha256`)과 `model.hwpml`을 둔다 — 명세에 `profile`이 없으면 `fake_write.py`가 템플릿 해시로 이 프로파일을 골라 그 모형(표지 키·앞부분 구조)으로 시험한다(결과 `profile_auto`). 내용 명세의 `profile`에 프로파일 JSON 경로를 지정하거나 `styles`로 역할을 재정의한다. 제목 스타일은 `{level}` 자리 하나를 포함해야 한다. 삽입 작업도 같은 프로파일을 지정한다.

## 쪽 배치 `layout`

프로파일(또는 명세 json)의 `layout`은 작성기의 쪽 배치 규칙을 켠다 — 모두 기본 꺼짐이라 기존 프로파일·명세는 예전과 같다. 명세에 `profile`이 없으면 작성기가 템플릿 해시(`template_sha256`)가 같은 설치 프로파일의 `layout`을 쓰고, 명세 json `layout`이 그 위에 덮는다(해시가 같은 프로파일의 `layout` 칸이 틀리면 명세 오류).

| 이름 | 동작 | 쓴 뒤 대조 |
|---|---|---|
| `section_gap` | 내용이 있는 절 뒤 다음 제목 앞에 본문 스타일 빈 문단 한 줄. 제목 바로 뒤 제목 앞에는 없다. 표 뒤에는 한/글이 둔 빈 문단이 그 빈 줄이 된다 | 빈 줄 자리 = 빈 문단 하나(두 줄이면 저장 안 함) |
| `table_float` | 표를 글자처럼 취급하지 않음(쪽 경계에서 나뉘게) · 자리 차지 · 가로 문단 기준 가운데 · 세로 문단 기준 · 글과 함께 움직임 · 셀 단위로 나눔 · 제목 줄 자동 반복. 표에는 '새 번호로 시작'을 넣지 않는다(배치 표 앞에 둘 수 없어 다음 표 번호를 되돌림 — 실측) — 그래서 캡션 없는 표가 있으면 명세 오류 | HWPML 표 속성(다르면 경고), 표 캡션 번호 |
| `table_header_row` | 모든 표 1행 칸을 제목 셀로(제목 줄 자동 반복이 듣게). 칸 등급 표(격자)는 `\|---\|` 제목 줄이 모두 `[[h]]`·`[[t]]`(가로로 합친 칸 포함)일 때만 | 칸마다 제목 셀 |
| `table_caption_required` | 캡션(`표: …`) 없는 표는 명세 오류 | — |
| `figure_heading_keep` | 그림 바로 앞 제목 문단에 '다음 문단과 함께'(제목이 앞 쪽 끝에 홀로 남지 않게) | 문단 모양(넣었다는데 없으면 저장 안 함) |
| `object_gap` | 표·그림 뒤 다음 내용 앞에 빈 줄 한 줄. 배치 표(글자처럼 끔) 뒤에는 표가 든 문단 줄이 그 빈 줄이라 빈 문단을 넣지 않는다 | 빈 줄 자리 |
| `table_keep` | 표 바로 앞 문단(본문 한 문단이면 그 앞 제목까지)에 '다음 문단과 함께'. 어림 높이(캡션 포함)가 본문 높이의 70% 이하인 짧은 표는 나누지 않는 글자처럼 취급으로 써서 앞 문단과 함께 다음 쪽으로 넘어가게 하고, 긴 표만 `table_float` 배치 표(셀 단위로 나눔) | 문단 모양 |

실측(drmHWP P-066·P-068, 공통 기술문서 템플릿): 글자처럼 취급한 표는 '셀 단위로 나눔'이어도 쪽에서 나뉘지 않는다. 배치 표는 '나누지 않음'이어도 뒤 문단이 앞 쪽에 남고 표만 다음 쪽으로 간다(P-074 N1) — 그래서 짧은 표는 글자처럼 취급. 그림 높이는 본문 높이에서 제목 한 줄·캡션 자리를 빼고 정한다(공통 템플릿 본문 237mm → 그림 215mm 까지).

프로파일의 `th/td`는 별도 표 서식이 없을 때 쓰는 기본 역할이다. 내용 명세에서 `table_style`을 지정하면 해당 JSON의 실제 칸 스타일을 우선한다. 새 템플릿으로 옮길 때 이 파일의 칸 스타일도 실제 템플릿에 맞춘다. 프로파일과 표 파일에 같은 상세 표 스타일 설정을 중복 저장하지 않는다.

번들의 `build_hwpx_template.py`와 `validate_hwpx_template.py`로 패키지를 재생성·구조 검사할 수 있다. 현재 번들은 ZIP/XML·ID 참조·표 격자 검사를 통과했으며, 한글 앱의 열림과 조판은 미검증이다. 실제 사용 환경에서 앱 검증 후 서식을 확정한다. 출처와 검사 범위는 `sources.json`을 참조한다.

시험 모형은 runtime/template_model.py로 패키지의 지원 필드에서 재생성하고 의미를 대조한다. 해시가 맞아도 스타일·글자·쪽·기본 개요 번호의 대응이 다르면 template_modeled=false다. 실제 조판·글꼴 렌더링과 복잡한 표·그림 템플릿은 이 모형의 검증 범위 밖이며 검사 결과의 unmodeled/unsupported를 확인한다.

프로젝트에서 검사할 때:

```bat
python .claude/skills/doc-writer/templates/technical-report/validate_hwpx_template.py --report output_docs/template_validation.json
python .claude/skills/doc-writer/runtime/template_model.py .claude/skills/doc-writer/templates/technical-report/template.package.zip --compare .claude/skills/doc-writer/templates/technical-report/model.hwpml --report output_docs/model_validation.json
```
