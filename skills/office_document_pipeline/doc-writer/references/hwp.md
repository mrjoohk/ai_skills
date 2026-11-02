# 한글 구조 판독과 부분 편집

실행 파일은 `<skill>/backends/hwp/scripts/hwpx_drm.py`(설치 후 `.claude/skills/doc-writer/backends/hwp/scripts/hwpx_drm.py`)다. 판독·필드·치환·그림 추출은 office-drm-bridge 요청으로 같은 backend를 실행하는 것이 기본이다(한/글이 있는 세션도). 직접 실행은 스킬 개발·시험이나 사용자 지시 때만. 지원 명령과 실제 인자는 `--help`로 확인한다.

먼저 텍스트와 필드·표·그림 구조를 판독하고, 실제 키·좌표를 찾아 해당 위치만 변경한다. `images`는 그림을 평문 파일로 추출한다. 문서 안에서만 그림을 옮길 때는 작성기의 `figure_pack.py`를 사용한다.

저장은 `preserve`로 원본의 보호 조건을 유지한다. `required`는 출력 보호를 요구한다. 보호 원본을 평문으로 저장한 결과는 성공으로 보고하지 않는다.

앱이 실제로 문서를 열었는지, 저장 후 다시 열린 문서의 필드·내용이 기대와 같은지 확인한다. 보호 표시만으로 내용 검증을 대신하지 않는다. 일반 `.hwpx`와 번들 `.package.zip` 템플릿은 HWPX 형식으로 연다.

스킬 개발의 E1~E6 실측 드라이버는 `backends/hwp/e2e/hwpx_drm_e2e.py`다. `--project-root` / `AI_PROJECT_ROOT`로 작업 프로젝트를 분리하고 같은 backend의 CLI를 사용한다. `--help`와 `backends/hwp/tests`의 판정 함수 검사는 앱을 열지 않는다. 실제 실측에는 현재 프로젝트의 합성 fixture·참고 문서·한글 환경이 필요하며 명시적으로 실행한다. 프로젝트 `tools/test_hwpx`의 배치는 런타임 의존성이 아니다.
