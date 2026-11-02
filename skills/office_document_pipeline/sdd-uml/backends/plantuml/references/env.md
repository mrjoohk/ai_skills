# plantuml backend — 고정 환경과 그리기·검사

같은 원본(.puml)이 팀원 누구에게서나 같은 그림이 되도록 그리기 엔진을 고정하고, 그린 그림의 연결선 겹침·글자 크기를 잰다.
SDD 밖(SRS 유스케이스, ICD 시퀀스 등)에서도 쓸 수 있는 엔진이다. 규칙 이름(L-1·L-2·G-4)은 sdd-uml 규격의 것이다.

| 자리 | 라이브러리 | 프로젝트 설치 |
|---|---|---|
| 엔진 | `backends/plantuml/scripts/plantuml_backend.py` | `.claude/skills/sdd-uml/backends/plantuml/scripts/` (예전 설치 `tools/plantuml/`) |
| jar | `backends/plantuml/vendor/plantuml-1.2022.12.jar` | 스킬과 함께 설치(`…/backends/plantuml/vendor/`) |
| 시험 | `backends/plantuml/tests/` | `…/backends/plantuml/tests/` |

## 고정 값

- PlantUML **1.2022.12**, SHA-256 `9014a0fb014fae37584edf1f4271b5f947b60376ba9a95546eb97e82f3b97f2f` — 그릴 때마다 대조.
  다른 자리의 jar 는 `SDD_UML_JAR`(경로) — 지문이 다르면 거절, 시험용으로만 `SDD_UML_UNPINNED=1`.
- Graphviz dot: Windows 는 jar 안 내장본 `dot - graphviz version 2.44.1 (20200629.0846)`(`DOT_VERSION_PIN`, 2026-10-27 실측).
  `GRAPHVIZ_DOT`·따로 설치한 Graphviz 는 쓰지 않는다(doctor 가 알린다). Linux 는 설치된 dot — 검증용.
- java: PATH 의 java, 없으면 `JAVA_HOME\bin\java`. JRE 8 이상(`winget install EclipseAdoptium.Temurin.17.JRE`).
- 글꼴: 호출하는 쪽이 이름·파일을 준다(sdd-uml 프로파일 `font`). Windows 가 아니면 `SDD_UML_FONT` 로 대체 글꼴을 줄 때만
  그린다 — 그 그림은 글꼴이 달라 제출하지 않는다.
- smetana(자바 배치 엔진)는 꺾인 선(ortho)을 못 그려 쓰지 않는다.

## 명령

```bat
python .claude\skills\sdd-uml\backends\plantuml\scripts\plantuml_backend.py doctor [--font "Malgun Gothic" --font-file malgun.ttf]
python .claude\skills\sdd-uml\backends\plantuml\scripts\plantuml_backend.py render <a.puml> [<b.puml> …] --out-dir <폴더>
python .claude\skills\sdd-uml\backends\plantuml\scripts\plantuml_backend.py check <그림.svg> --kind CLS
```

- `doctor`: java·jar 지문·PlantUML 판·dot 시험·글꼴 → 끝 코드 0/3.
- `render`: 파일마다 `-failfast2` 로 PNG·SVG. 끝 코드·오류 화면 글(Syntax Error, GraphViz has crashed …)을 보고 문법 오류
  그림은 버린다. 원본 옆 `sdd_style.puml` 을 `!include` 로 읽는다.
- `check`: SVG 에서 도형·연결선을 읽어 겹침을 찾는다 — L-1 선이 자기 끝이 아닌 도형을 지남, L-2 두 선의 곧은 마디가 겹침.
  `--kind` 는 `CLS`(클래스 `elem_*`, 선 `link_*`)·`ACT`(rect·polygon·ellipse, 레인 선 제외). 함수 `overlaps` 는 `CLS_DETAIL` 도 받는다.

## 함수(다른 도구가 부를 때)

| 함수 | 하는 일 |
|---|---|
| `check_jar()` · `java_exe()` · `run_jar(args, cwd)` · `dot_info(jar)` | 환경 |
| `env_signature(font_name)` | 보고에 남길 지문(jar·dot·글꼴·OS) |
| `render_one(stem, text, workdir, jar)` | 한 원본 → (png, svg, 오류 글). 그리기 전 차단에 걸리면 원본도 쓰지 않고 그리지 않는다 |
| `unsafe_text(text, workdir=None)` | 그리기 전 차단 사유 — 작업 폴더의 `<이름>_style.puml` 하나를 `!include` 하는 줄 말고 전처리 지시(`!…`)·전처리 함수(`%이름(…)`, 주석 안도)·`<img …>`·줄 끝 `\` 이음(PlantUML 은 다음 줄과 이어 붙인 뒤 전처리)·보이지 않는 글자. PlantUML 이 파일·환경 변수·네트워크를 읽어 그림에 실을 수 있어서 막는다(2026-11-02) |
| `overlaps(svg, kind, margin=3.0)` | 겹침 목록 `[{rule, connector, shape, points}]` |
| `figure_size(png, svg, dpi, body_w_mm, body_h_mm)` | 본문에 넣을 (가로 mm, 세로 mm, 가장 작은 글자 pt) — SVG 의 가장 작은 font-size × 72/dpi × 줄인 비율 |
| `doctor(rep, font_name, font_file)` | 점검 → 문제 목록 |

PlantUML 판을 바꾸면 `JAR_NAME`·`JAR_VERSION`·`JAR_SHA256`·`DOT_VERSION_PIN` 과 jar 를 함께 바꾸고, 이 backend 를 쓰는 도구의
샘플을 다시 그려 눈으로 대조한다(sdd-uml: `runtime/samples/MHS`).
