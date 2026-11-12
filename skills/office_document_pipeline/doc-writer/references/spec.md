# 한글 내용 명세

시작 파일은 `runtime/samples/minimal_spec.md`다(설치 후 `.claude/skills/doc-writer/runtime/samples/`). 명세 앞의 JSON에 경로·프로파일을, 뒤의 Markdown에 내용을 둔다.

```json
{
  "template": "document_templates/technical-report/template.package.zip",
  "profile": "technical-report",
  "out": "output_docs/report.hwpx",
  "table_style": "document_templates/technical-report/table_style.json",
  "protection": "preserve",
  "keys": {}
}
```

경로는 대상 프로젝트 루트 기준이다. 제목(`#`~`#######`), 본문, `-` 항목, `>` 미작성 표시, 표·그림 캡션과 `{{절:제목}}` 참조를 사용한다. 정확한 문법과 검사 옵션은 `write_doc.py --help`와 샘플을 확인한다. 첫 제목은 선택한 템플릿의 본문 시작 제목과 일치시킨다.

공용 스킬은 작업 프로젝트를 cwd로 실행하거나 `--project-root <프로젝트>` / `AI_PROJECT_ROOT`를 지정한다. 아래 `.claude/skills/doc-writer`는 프로젝트 사본 예시다. 공용 설치에서는 catalog·현재 스킬 위치로 찾은 실제 doc-writer 경로로 바꾼다. 상대 입력·출력·서식은 실제 프로젝트 기준으로 유지한다.

기본 명세를 쓸 때 선택한 `doc-writer/templates/technical-report/` 서식 파일을 프로젝트 `document_templates/technical-report/`에 준비한다. 기존 파일이 다르면 보존하고 현재 프로젝트 서식을 사용한다. 공용 설치만으로 프로젝트 서식이 생성되지는 않는다.

표 칸 글자 `^^`는 바로 위 칸과 세로 병합이다(같은 CSC 처럼 이어지는 값 — 제목 줄과는 합치지 않는다, 제목 줄 없는 표는 첫 줄과도 된다, 합친 칸 글자는 가운데 정렬). 칸 글자 `<<`는 왼쪽 칸과 가로 병합이다 — 제목 줄(한 칸 제목이 두 칸 이상을 덮을 때)과 본문 줄(성적서 식별 칸처럼 값 하나가 여러 칸을 덮을 때) 모두 쓴다. 둘을 함께 쓰면 여러 줄·여러 칸 묶음이다: 왼쪽 위 칸에 글자, 그 줄 오른쪽 칸들 `<<`, 그 아래 줄들은 모두 `^^`(묶음 안 나머지 칸은 `^^`·`<<` 어느 쪽도) — 예 `| 수락시험 성적서 | << | 시험자 |` / `| ^^ | ^^ | (서명) |`. 묶음은 네모여야 하고, 어느 묶음에도 들지 않는 `^^`·`<<`(맨 왼쪽 `<<`, 세로로 합친 칸 오른쪽 `<<` 등)는 명세 오류다. 가로로 합친 칸 글자는 칸 너비 맞춤에서 첫 칸 너비로 재지 않는다. 쓴 뒤 한/글 표의 병합(RowSpan·ColSpan)을 대조해 다르면 저장하지 않는다.

문단 한 줄 전체를 `**글자**` 로 쓰면 그 문단을 굵게 한다(안에 `**` 가 또 있으면 글자 그대로). 줄 하나 `[쪽 나눔]` 은 다음 제목·문단·항목·메모 문단 앞에서 쪽을 나눈다(문단 모양 '문단 앞에서 쪽 나눔', 그 앞 빈 줄 문단은 두지 않음 — 표·그림 앞에는 못 쓴다). 명세 json `style_para`(선택) `{"스타일 이름": {"BreakLatinWord": "단어|하이픈|글자", "BreakNonLatinWord": "어절|글자"}}` 는 그 스타일 문단(표 칸 포함)마다 줄 나눔 기준을 직접 입힌다 — 템플릿 스타일 정의는 바꾸지 않는다. 셋 다 쓴 뒤 HWPML 로 대조해 다르면 경고한다.

표 칸 글자 앞 `[[h]]`(회색 머리)·`[[b]]`(굵게)·`[[t]]`(머리 스타일, 배경 없음)·`[[c]]`(가운데)·`[[n]]`(도움말)은 칸 등급이다 — 등급이 있는 표는 칸 너비가 모두 같은 격자 표로 쓰고(여러 칸을 `<<` 로 합쳐 줄마다 다른 칸 나눔), 첫 열 배경·제목 셀은 쓰지 않는다. 표 칸 안 `<br>` 로 나눈 한 줄 전체가 `![설명](저장소 안 그림 "가로x세로")` 이면 그 칸 그 자리에 그림을 넣는다(칸 그림 — 크기 mm 필수·160x200 이하, 파일이 없으면 명세 오류, 캡션·번호 없음, 쓴 뒤 칸 그림 수 대조). `{{쪽:제목}}`·`{{절쪽:제목}}` 은 `{{절:제목}}` 처럼 절을 가리키되 '번호(p쪽)'·'번호 제목(p쪽)' 으로 쓴다 — 쪽은 본문을 다 쓴 뒤 그 제목 문단의 인쇄 쪽 번호를 읽어 넣는다.

명세 json `layout`(선택)은 쪽 배치 규칙(절 사이 빈 줄·표 쪽 나눔·1행 제목 셀·표 캡션 필수·그림 앞 제목 붙이기)을 켜고 끈다 — 없으면 프로파일 값([템플릿과 프로파일](profiles.md#쪽-배치-layout)).

그림은 `![캡션](저장소 안 그림 파일 "가로x세로")`(png·jpg·jpeg·bmp·gif·wmf·emf, 크기 mm 생략 가능 — wmf·emf 는 한/글이 벡터로 넣는다)로 넣는다. `insert_doc.py` 블록 명세도 같은 그림 파일 줄과 `![캡션](hwpx:출처.hwpx#번호)`(출처 문서의 번호째 그림을 한글 안에서 옮김)를 받는다. 표·`>`·`{{…}}`는 끼워 넣기 명세에 쓰지 않는다.

문서는 office-drm-bridge 연산 `write`(새 문서)·`insert`·`figpack` 으로 쓴다(기본 — 한/글이 있는 세션도). `write`는 가짜 쓰기 판정을 먼저 통과해야 한/글을 띄운다. 아래 직접 명령은 스킬을 고치거나 시험할 때와 사용자가 직접 실행을 지시했을 때만 쓴다.

```bat
python .claude/skills/doc-writer/runtime/write_doc.py --help
python .claude/skills/doc-writer/runtime/fake_write.py <명세.md> <시험결과.json> --dummy
python .claude/skills/doc-writer/runtime/insert_doc.py --help
python .claude/skills/doc-writer/runtime/figure_pack.py --help
```

새 작성은 `write_doc.py`, 기존 문서에 추가는 `insert_doc.py`, 문서 내 그림 재사용은 `figure_pack.py`로 처리한다. `insert_doc.py`에 대상과 동일한 `--profile`을 지정한다. 기존 문서의 원본을 출력으로 사용할 때는 현재 요청의 덮어쓰기 범위를 확인한다.

가짜 COM은 번들 모형과 일치하는 템플릿만 검증한다(`template_modeled`). 명세에 `profile`이 없으면 가짜 쓰기는 템플릿 해시가 같은 설치 프로파일(프로젝트 `document_templates/*`, 스킬 `templates/*`)의 모형을 고른다 — 프로젝트 고유·보호 템플릿은 그 프로젝트가 모형 프로파일을 둔다([템플릿과 프로파일](profiles.md)). 사용자 서식을 쓸 때는 대응 모형을 제공하거나 실제 앱 시험을 사용하며, 알 수 없는 템플릿을 통과시킨 것으로 보고하지 않는다.
