# office-drm-bridge v1.5 — Office 그림 내보내기(render) · 2026-11-02

## 계기

DocuRay 보호 PowerPoint(통합시험 환경 ALE 시퀀스 3장)를 `read`·`dump`로 열었더니 슬라이드마다 제목과 노트 번호만 나왔다. 시퀀스는 화살표 도형·그림으로 그려져 글자로 추출되지 않았고, 브리지에는 Office 그림을 받는 연산이 없었다(`images`는 한/글 전용). 사용자가 슬라이드를 직접 캡처해 넘겨야 했다.

## 반영

| 위치 | 내용 |
|---|---|
| `doc-writer/backends/office-reader/scripts/render_office_doc.py` (새 파일) | 허용 앱 COM으로 PowerPoint 슬라이드(`Slide.Export` PNG, 가로 `--width`·세로는 슬라이드 비율), Word 쪽(인쇄 모양 `Pages(i).EnhMetaFileBits` EMF → Pillow로 PNG), Excel 차트(`Chart.Export` PNG)를 새 폴더에 쓴다. `--pages 1,3-5`. 목록 `render.json`(종류·번호·파일·크기·sha256 — 문서 글자 없음). 출력 폴더가 이미 있거나 PowerPoint 창이 열려 있으면 앱을 띄우지 않고 거부. 읽기 전용으로 열고 자기 문서·앱만 닫는다. 복호화·키 추출 없음 |
| `office-drm-bridge/scripts/bridge_core.py` | v1.5. Office 연산 `render`(`out_dir` 선택·`pages`·`width` 320~4000). 기본 출력 `bridge/quarantine/<id>_render/`(보존 기간·`purge` 대상), `out_dir`는 `output_docs/`·`review_docs/` 아래 새 폴더만. 로그는 outbox(경로·건수·파일 이름만). 결과에 `plaintext_outputs: true` |
| `bridge_worker.py`·`bridge_client.py` | 백엔드 경로·시작 점검 줄, 도움말 |
| `SKILL.md`·`references/session_environment.md`·`doc-writer/references/office.md`·`office-reader/references/pitfalls.md` | 연산 표·사용 조건·평문 취급 |
| `skills/pipelines.json` | doc-writer 필수 파일에 새 스크립트 |

한/글 문서는 기존 `images`(포함된 그림 꺼내기)·`figpack`을 그대로 쓴다. `render`는 Office 확장자에만 허용된다.

## 검증

| 검사 | 결과 |
|---|---|
| 브리지 시험(`office-drm-bridge/tests`) | Python 3.10·3.13 모두 통과(기존 172 → 178, 스크립트 시험 12 별도 — 합계 190). 새 시험: render 명령줄·기본 quarantine·out_dir·purge·실패, 거부 11종(pages 꼴·width 범위·out_dir 위치·기존 폴더·한/글 확장자·알 수 없는 인자), 변이 M10(pages 꼴 검사를 끄면 거부 시험 실패) |
| 스크립트 가짜 COM 시험(`tests/test_render_script.py`, 12개) | PowerPoint 비율·선택·실패 시 닫기, Word 인쇄 모양·EMF, Excel 차트 순서·읽기 전용, 거부(기존 폴더·꼴·창 열림·확장자·빈 결과). 음성 대조 4종: 출력 폴더·창·빈 결과·번호 범위 검사를 각각 끄면 대응 시험이 실패 |
| 설치 계약(`scripts/tests`, Python 3.13) | 58 통과(3 건너뜀). Python 3.10에서는 기존 HWP e2e 시험이 `enterContext`(3.11+) 때문에 오류 — 이번 변경과 무관 |
| 실제 앱(hqsUI P-039, 워커 v1.5) | DocuRay PowerPoint 3장 → slide PNG 1600×900, 눈으로 내용 확인. 합성 Excel → 차트 PNG. 합성 Word → 처음엔 EMF만(Pillow 10+ `_inch`가 짝이라 `tuple / float`) → `emf_to_png` 고친 뒤 EMF+PNG, 쪽 내용 확인. 평문 결과 purge |
| 회귀 시험 추가 | `TestEmfToPng`(짝·수 하나 `_inch`) — 고친 줄을 되돌리면 실패 |

## 한계

- DocuRay 등 보호 제품이 앱의 그림 내보내기를 막으면 실패로 끝난다(우회하지 않는다).
- Word PNG 변환은 워커에 Pillow가 있을 때만. 없으면 EMF만 남는다.
- Excel 셀 범위·도형 그림은 클립보드 복사가 필요해 넣지 않았다.
