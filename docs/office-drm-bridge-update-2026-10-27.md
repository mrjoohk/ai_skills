# office-drm-bridge 비교·반영 — 2026-10-27

`compare/office-drm-bridge/`의 소스·문서·배포 지문 9개를 `skills/office_document_pipeline/office-drm-bridge/`와 비교했다. 추가본은 그림 파일 명세 검사(P-053)가 새롭지만, 백엔드 경로·보호 정책·시험 경로는 현재 정본 통합 전 구조다. 그림 검사와 관련 시험을 선택 반영하고 현재 설치·보호 계약을 유지했다. 비교 원본과 기존 사용자 수정은 보존했다.

## 파일별 판단

| 추가본 | 판단·반영 |
|---|---|
| `scripts/bridge_core.py` | `INSERT_IMG_LINE`·`IMG_EXT`와 그림 파일 경로·확장자·존재 검사를 반영. 현재 `protection=preserve|required`, 보호된 출처의 요구 승격, 실패·알 수 없는 컨테이너 격리는 유지 |
| `tests/test_bridge_hwpx.py` | 그림 파일 정상·거부 사례와 변이 M29를 반영. 정본·설치본의 실제 작성기 및 한글 CLI를 찾는 기존 경로는 유지 |
| `SKILL.md`, `references/session_environment.md` | 필드/자리표시자 편집 선택, 치환 범위, 그림 명세, 결과 위치, 실패 처리 설명을 현재 계약에 맞게 통합 |
| `scripts/bridge_worker.py` | 현재 `doc-writer/backends/office-reader`·`office-writer`·`hwp` 경로 유지. 추가본의 폐기된 분리 스킬 경로로 되돌리지 않음 |
| `scripts/run_bridge_worker.bat` | 현재의 `python "%~dp0bridge_worker.py"` 유지. 추가본의 `.claude/skills/` 고정 경로는 Codex `.agents/skills/` 설치와 맞지 않음 |
| `scripts/bridge_client.py`, `tests/test_bridge.py` | 정본과 동일하여 유지 |
| `insert_pin.json` | 다른 프로젝트의 도구 지문이므로 정본·설치본에 복사하지 않음. 현재 대상 프로젝트에서 도구를 검토하고 기록 |

추가본에 없는 `references/deployment.md`와 `tests/test_protection.py`는 유지했다. `__pycache__`·`.pyc`, 특정 프로젝트의 절대 경로·승인 번호·실측 이력도 정본으로 옮기지 않았다. 배포 문서는 Claude·Codex 설치 위치와 그림 삽입 조건을 보강했다.

## 반영된 검사

- 명세의 `![캡션](reference/그림.png "80x40")`를 인식한다. 크기는 생략할 수 있다.
- png·jpg·jpeg·bmp·gif만 허용한다. 프로젝트 밖, `.git/`·`bridge/`, 없는 파일, 잘못된 확장자·그림 줄은 거절한다.
- 기존 `hwpx:출처.hwpx#번호` 문법, 도구 지문 대조, 검증한 명세 사본 실행을 유지한다.
- 정상 사례와 거부 사례를 보강했다. 변이 M29는 그림 줄 검사를 느슨하게 하거나 xlsx를 그림 확장자로 허용하면 대응 시험이 실패하는지 확인한다.

## 작성기 지원 한계

**그림 파일 경로 검사와 실제 그림 파일 삽입은 다르다.** 현재 번들 [insert_doc.py](../skills/office_document_pipeline/doc-writer/runtime/insert_doc.py)는 `hwpx:출처#번호`만 지원한다. 실제 파서로 문서 출처 명세의 수락과 PNG 명세의 `SpecError`(종료코드 2)를 확인했다. 추가본에는 이를 지원하는 최신 작성기가 포함되어 있지 않아, COM 삽입 동작을 추정해서 확장하지 않았다.

이번 변경으로 브리지는 그림 파일을 지원하는 작성기의 명세 경로를 검증할 수 있다. 실제 사용에는 해당 작성기의 구현·시험·현재 프로젝트 배포 지문이 필요하다. 이 라이브러리의 작성기로 PNG 삽입이 완료된 것으로 보고하지 않는다.

> 후속(같은 날): 그림 파일 넣기(InsertPicture + 캡션 넣기)를 drmHWP P-053 작성기에서 정본 `insert_doc.py`·`tests/test_insert.py`로 옮겼다 — [sdd-uml 스킬 추가·doc-writer 갱신](sdd-uml-skill-2026-10-27.md). 실제 한글 열림·조판은 대상 프로젝트의 Windows 실행으로 확인한다.

## 검증

| 검증 | 결과 |
|---|---|
| 정본 브리지 시험 | 138건 중 137 통과, 1 조건부 제외 |
| Claude 임시 설치본 브리지 시험 | 138건 중 137 통과, 1 조건부 제외 |
| Codex 임시 설치본 브리지 시험 | 138건 중 137 통과, 1 조건부 제외 |
| 설치기 회귀 시험 | 14건 모두 통과 |
| 양쪽 설치본 `--check` | 정본과 일치 |
| 설치본 경로 | 두 런타임 모두 backend 3개 존재, 배치 파일의 자기 위치 실행, 외부 프로젝트 지문 미배포 확인 |
| 스킬 frontmatter·이름·미완성 표식 검사 | `quick_validate.py` 통과 |
| 변경 파일 공백 검사 | `git diff --check` 통과 |

조건부 제외는 Windows의 심볼릭 링크 생성 권한이 필요한 시험 1건이다. 추가 변이 시험과 실제 backend CLI 파서 연계 시험은 통과했다. 실제 Office·한글 COM, DRM 저장, 사용자 프로젝트 워커는 실행하지 않았다.

정본 시험 재현:

```powershell
python -B -X utf8 -W ignore::ResourceWarning -m unittest discover -s skills/office_document_pipeline/office-drm-bridge/tests
python -B -X utf8 -m unittest discover -s scripts/tests -p test_install_skills.py
```

스킬 이름·파일 구성·리소스 수는 동일하므로 `pipelines.json`, 설치기 코드와 스킬 카탈로그의 등록 계약 변경은 필요하지 않다. 설치기는 수정된 정본 파일을 기존 경로로 배포한다. 실제 프로젝트에는 설치하지 않았으며, 이번 보고서는 [README 자료 찾기](../README.md)에 연결했다.
