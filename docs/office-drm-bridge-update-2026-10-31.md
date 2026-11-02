# drmHWP 브리지·HWP 스크립트 비교와 반영 · 2026-10-31

## 비교 기준과 결과

사용자가 지정한 `../drmHWP/.claude/skills/office-drm-bridge`, `../drmHWP/.claude/skills/doc-writer/backends/hwp`, `../drmHWP/tools/test_hwpx`를 정본과 비교했다. 두 프로젝트의 스킬 폴더는 링크가 아닌 별도 디렉터리다. 바이트코드·캐시를 제외하고 텍스트 CRLF를 LF로 정규화해 비교했다. 시간순 추측 대신 파일 내용과 실제 호출 관계를 확인했다.

| 입력 | 최초 비교 | 판단 |
|---|---|---|
| drmHWP 브리지 | 11개 파일 전부 정본과 동일 | 최신 기능 이미 반영. 원본을 다시 덮어쓰지 않음 |
| drmHWP doc-writer HWP backend | 22개 파일 전부 정본과 동일 | 현재 보호·판독·그림 처리 유지 |
| drmHWP doc-writer runtime | 23개 파일 전부 정본과 동일 | 표 병합·정렬·배치 개선까지 이미 반영 |
| tools/test_hwpx/hwpx_drm_e2e.py | HWP 테스트가 참조하지만 정본에는 없음 | 스킬 안 e2e/로 가져오고 공용·프로젝트 경로 분리 |
| tools/test_hwpx/layout_poc*.py·관련 test | 개발 실측 도구. production에서 import·실행하지 않음 | 기능별 정본 구현·회귀 검사를 확인하고 원본 유지 |
| tools/hwpx-drm/scripts | 정본과 5개 파일 차이 | 프로젝트 tools 쪽이 이전 보호 정책·그림 형식 지원이므로 정본에 덮어쓰지 않음 |
| tools/doc-writer | 여러 이전 파일·추가 파일 누락 | 최신 .claude/skills/doc-writer/runtime과 정본을 기준으로 유지 |

비교 입력 tree SHA-256(상대 경로·NUL·정규화한 파일 내용을 순서대로 누적):

- 브리지: `bf3932ef7ee476f8d583a6c586ec1a86e2b497ab053c9f6277505a2d721da530`
- HWP backend: `7ddbbe47a5f1b3edd975516fa8e69d8e912b48a0efb71a83acd4ca3520e0c95c`
- runtime: `121233e035bb88987f09e792d57b59e0d4b952035023e295facb73b6944dac7f`
- 원본 E2E 파일(바이트 SHA-256): `acdcb28cff5710375fccbf17a4b7c3c6089ddcd11af509768816445779e379fa`

## 사용 관계와 반영

브리지는 doc-writer의 backend/runtime을 호출하며 `tools/test_hwpx`를 호출하지 않는다. HWP production도 그 폴더를 import하지 않는다. HWP `tests/test_e2e_driver.py`가 E2E 드라이버의 파일 생성 감시(snapshot)를 검사하지만 정본·일반 설치본에는 해당 드라이버가 없어 검사가 건너뛰어지고 있었다.

드라이버를 `doc-writer/backends/hwp/e2e/hwpx_drm_e2e.py`로 포함하고, 실제 프로젝트와 같은 스킬의 backend CLI 경로를 분리한다. 프로젝트 copy 설치의 기존 tools 시험도 동작하도록 `tools/hwpx-drm/e2e` 배포와 필수 리소스 계약을 함께 추가한다. 사용자 공용 링크는 새 리소스를 자동으로 제공하며 `--without-project-tools`에서도 스킬 안 리소스는 유지한다.

한글 실행 파일은 `--hwp-exe` / `HWP_EXE`, PATH 또는 설치 폴더로 찾는다. 원본의 `C:\Program Files (x86)\Hnc\Office 2024\...` 고정값을 배포 조건으로 삼지 않는다. 공용 코드 경로가 프로젝트 밖에 있어도 보고서 경로 표현이 실패하지 않도록 했다. 독립 검토에서 원본과 적용본의 판정식 31개 AST가 동일함을 확인했다.

실측 E1~E6 자체는 이번 작업에서 실행하지 않는다. import·도움말·단위 검사는 한글을 띄우지 않아야 한다. 실제 문서 원본 불변·보호 저장·작업 프로젝트 안 결과 위치와 파일 생성 감시 조건은 유지한다. 프로젝트별 실측 fixture·서식·HWP 설치 환경은 별도 입력이다.

최근 `layout_poc4.py`의 병합 칸 가운데 정렬·제목 행 가로 병합은 현재 `write_doc.py`의 `^^`·`<<` 파싱, `merge_down` 및 `table_style.py`의 RowSpan/ColSpan·정렬·테두리 검사로 반영되어 있다. P-076의 짧은 표 TreatAsChar 재설정도 현재 코드에 있다. 원본 PROJECT_RULES의 D-069에 사용자 화면 확인 기록이 있지만, 이를 다른 프로젝트의 실측 통과로 승계하지 않는다. 프로젝트 절대 경로가 든 배치·실측 기록·원문서는 정본에 옮기지 않는다.

브리지 SKILL의 옛 'bat이 자기 위치에서 프로젝트로 이동' 설명을 실제 cwd 유지/명시 root 동작에 맞췄다. Office README의 'Windows 밖에서만 브리지' 설명도 현재 기본 브리지 계약에 맞췄다.

## 검증

| 검사 | 결과 |
|---|---|
| HWP backend 전체 | 150개 통과, 실패·오류·SKIP 0. 누락 드라이버 때문에 건너뛰던 기존 snapshot 검사 2개도 실행 |
| bridge 전체 | 171개 실행, 실패·오류 0, Windows 심볼릭 링크 생성 권한(WinError 1314) 조건으로 1개 SKIP |
| scripts 전체 | 58개 통과, 실패·오류·SKIP 0 |
| 설치본 E2E 검사 | 위 설치 통합 검사 안에서 Claude·Codex·tools 배포 각각 도움말과 판정 함수 검사 10개 통과. 프로젝트 _drmtest 생성 없음 |
| 원본 판정식 보존 | `check(...)`의 판정식 AST 31개 동일 |
| 현재 공용 설치·기본 시작 팩 | 두 `--check` 통과. 사용자 양쪽 링크에서 새 E2E 드라이버 존재 확인 |
| 기존 production 코드 지문 | 최종 대조 일치. scripts/runtime을 변경하지 않아 기존 pin 유지 |
| 원본 불변 | drmHWP 브리지·HWP·runtime 비교 입력의 tree SHA-256이 작업 전후 동일. 원본 E2E 바이트 SHA-256도 동일 |
| 변경 파일 공백 검사 | `git diff --check` 통과 |

직접 실행한 상위 회귀 검사 합계는 379개이며 실패·오류 0, 조건부 SKIP 1개다. 실제 COM·E1~E6 실측·사용자 프로젝트 워커·PoC 배치는 실행하지 않았다. 그 결과를 이번 검사 통과로 대신하지 않는다.

독립 검토에서 발견한 'stale AI_PROJECT_ROOT가 CLI 파싱 전 실패해 --help·명시 경로를 막는 문제'도 수정했다. import는 검증 없는 cwd 초기값을 사용하고, 실제 검증은 인자 파싱 후 수행한다. 잘못된 환경변수에서도 도움말과 명시 프로젝트 우선 적용이 동작하는 회귀 검사를 포함했다.

최종 E2E 적용본 SHA-256: `8c00c15c7adc08faeac864b9bb6d0758e6468075b7263d1c101d19006ab26776`.
