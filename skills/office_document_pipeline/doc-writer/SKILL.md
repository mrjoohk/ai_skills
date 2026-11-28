---
name: doc-writer
description: Office·한글 문서의 판독, 기존 서식 채우기·수정, 내용 명세에서 기술문서 작성을 처리한다. .docx·.xlsx·.pptx·.hwp·.hwpx 및 앱 COM이 필요한 문서에 사용한다.
---

# 문서 작성과 편집

요청한 문서와 목적에 맞는 모드만 선택한다. 프로젝트명·기관·버전·출력 위치는 현재 입력에서 정하며 과거 프로젝트의 값을 기본값으로 쓰지 않는다.

| 작업 | 읽을 지침 | 실행 도구 |
|---|---|---|
| **수정·작성 요청의 첫 단계: DRM 판별과 지침 갈래** | [DRM 판별과 갈래](references/routing.md) | `scripts/route_doc.py` |
| Office 판독, 자리표시 채우기, 기존 내용 교체 | [Office](references/office.md) | `backends/office-reader`, `backends/office-writer` |
| 한글 구조 판독·필드·표·그림·부분 수정 | [한글](references/hwp.md) | `backends/hwp` |
| 새 한글 기술문서 작성, 기존 문서에 절 삽입 | [내용 명세](references/spec.md) | `runtime/` (스킬 안 — 프로젝트 `tools/` 불필요) |
| 서식 선택·새 서식 추가 | [템플릿과 프로파일](references/profiles.md) | `templates/` |

0. 고치거나 쓸 파일과 출력 위치를 `route_doc.py` 로 판별한다. 그 결과 갈래(`protected`·`decrypted`·`plain`·`new`)의 규칙을 따른다. 명세 → 문서, search → replace, 지문, 대조 같은 결정론적 기능은 갈래와 관계없이 같다.
1. 입력·출력·서식·출처를 확인한다. 프로젝트 규칙은 제공되거나 실제 존재하는 것을 적용한다. 특정 이름의 규칙 파일을 필수로 가정하지 않는다.
2. 판독은 먼저 파일 형식을 확인한다. 일반 형식은 지원 라이브러리로, 보호·레거시 문서는 설치된 앱으로 처리한다.
3. 새 작성은 선택한 템플릿에 내용을 채운다. 기존 문서의 부분 수정은 전체 재생성 대신 해당 위치만 편집한다.
4. 저장 후 다시 열기와 변경 내용 대조를 확인한다. 보호된 원본은 보호를 유지한다. 평문 원본의 보호 여부는 요청과 환경 정책에 따른다.
5. 산출물·미작성 항목·실제 검증 결과를 보고한다. 가짜 COM 시험이나 구조 검사 통과를 앱 열림·조판 검증으로 표현하지 않는다.

공용 설치는 저장소의 `scripts/setup_shared_skills.py`로 PC마다 한 번 수행한다. 고정 프로젝트 사본은 `scripts/install_skills.py --pipeline office-documents --project-root <대상>`으로 설치할 수 있다. 스킬 하나에 지침·백엔드·작성기(`runtime/`)·템플릿이 모두 들어 있어 스킬만 설치하면 실행된다. 실행 파일은 실제 스킬 경로에서 찾고, 작업 프로젝트에서 실행하거나 `--project-root` / `AI_PROJECT_ROOT`로 프로젝트를 명시한다. 설치 위치는 입력·출력 프로젝트를 뜻하지 않는다. 작성기는 같은 스킬의 `backends/hwp`를 쓴다. 예전 설치의 `tools/doc-writer`·`tools/hwpx-drm`도 그대로 돌지만 스킬 안 작성기는 그것을 가져오지 않는다.

공용 설치는 프로젝트 서식을 자동 복사하지 않는다. 문서를 작성할 때 선택한 번들 서식의 파일을 프로젝트 `document_templates/<id>/`에 준비하고 명세에 그 상대 경로를 쓴다. 기존 프로젝트 서식·수정본을 덮어쓰지 않는다. 기본 샘플의 `document_templates/technical-report/`에는 선택한 템플릿 패키지와 가짜 쓰기에 필요한 profile·model·table_style 자원이 있어야 한다. 공용 코드는 공유하고, 해당 문서에 사용할 서식만 프로젝트에 준비한다.

문서 작업(판독·채우기·치환·새 문서 쓰기·끼워 넣기·그림)은 **office-drm-bridge 워커 요청이 기본**이다 — 한/글·Office 가 있는 Windows 세션에서도 같다. 브리지가 작성 도구 지문·경로·보호 조건·평문 격리·감사 기록을 맡는다. 작성기·backend 를 직접 실행하는 것은 스킬 자체를 고치거나 시험할 때(PoC·단위 시험·가짜 쓰기·지문 다시 기록)와 사용자가 직접 실행을 지시했을 때뿐이며, 그때도 보호 원칙은 같다. 브리지의 연산·파일 처리 계약은 `office-drm-bridge` 스킬을 따른다.
