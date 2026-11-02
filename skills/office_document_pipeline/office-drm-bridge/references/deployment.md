# 브리지 배포와 검증

라이브러리 루트에서 설치한다(명령 프롬프트).

```bat
python scripts/install_skills.py --pipeline office-documents --project-root <대상>
```

공용 설치의 기본 명령은 `python -B scripts/setup_shared_skills.py`다. 사용자 스킬 폴더를 정본에 연결하며 프로젝트마다 복사하지 않는다. 고정 사본을 설치하면 `office-drm-bridge`·`doc-writer`(SDD 작업이면 `sdd-uml`, ICD 작업이면 `icd-writer`·`sdd-uml`도)는 `.claude/skills/` 아래에 나란히 놓인다. `--target codex`는 `.agents/skills/`, `--target both`는 양쪽에 설치한다. 워커는 같은 정본 분류 폴더 또는 같은 skills 폴더의 backend·runtime을 사용한다. `run_bridge_worker.bat`는 작업 디렉터리를 스킬 위치로 바꾸지 않는다. 실제 프로젝트에서 실행하거나 `--root <프로젝트>` / `AI_PROJECT_ROOT`를 지정한다. 프로젝트 `tools/`는 필요하지 않다.

설치기는 추가 프로젝트 파일을 보존하며 다른 내용의 기존 파일은 `--overwrite`를 명시하기 전 교체하지 않는다. 문서 템플릿·출처·서식과 Windows 앱·pywin32는 대상 프로젝트가 제공한다. 프로젝트 고유 템플릿으로 가짜 쓰기를 하려면 그 템플릿 해시·흉내 모형을 담은 프로파일을 `document_templates/<id>/profile.json`에 둔다([템플릿과 프로파일](../../doc-writer/references/profiles.md)). 그림 변환에는 Pillow가 필요할 수 있다. 실제 보호 저장에는 해당 환경의 보호 제품과 앱 정책이 필요하다. 평문만 사용하는 프로젝트에는 보호 제품이 필요하지 않다.

## 작성 도구 지문

원격 요청으로 작성 도구가 바뀐 뒤 실행되는 일을 막기 위해 `insert_pin.json`에 `doc-writer/runtime`과 `doc-writer/backends/hwp/scripts`(*.py)의 지문을 둔다. sdd-uml 스킬이 같은 skills 폴더에 있으면 `sdd-uml/runtime`·`sdd-uml/backends/plantuml/scripts`도 싣고, 연산마다 그 스킬의 지문만 본다(sdd-uml 을 고치면 `sdd`·`icd`, doc-writer 를 고치면 `insert`·`figpack`·`write`만 거절). icd-writer 스킬이 있으면 `icd-writer/runtime`도 싣고, `icd`는 그 지문과 sdd-uml 지문을 함께 본다(icd 도구가 sdd-uml 엔진·lint 를 불러 쓴다 — icd-writer 를 고치면 `icd`만 거절). PlantUML jar 는 sdd-uml 이 쓸 때마다 SHA-256 으로 대조한다. 라이브러리는 스킬과 함께 현재 지문을 싣는다 — 설치 직후 그대로 동작하고, 설치 뒤 도구 코드가 바뀌면 `insert`·`figpack`·`write`는 거절된다. 도구를 의도해 고쳤다면 변경 내용을 검토한 뒤 지문을 다시 적는다.

```bat
python -c "import sys; sys.path.insert(0, '.claude/skills/office-drm-bridge/scripts'); import bridge_core; bridge_core.write_pin()"
```

브리지는 고정된 스킬 코드·지문과 실제 프로젝트 입력·출력 경계를 각각 확인한다. 워커는 작성기에 실제 프로젝트를 전달한다. 다른 프로젝트의 승인 이력은 복사하지 않는다. 공유 코드를 의도해 갱신한 경우 검토·검사 후 이 정본의 코드 지문을 갱신한다.

## 앱을 열지 않는 시험

설치된 프로젝트 루트에서 가짜 COM·합성 fixture를 사용한다.

```bat
python -m unittest discover -s .claude/skills/doc-writer/runtime/tests
python -m unittest discover -s .claude/skills/doc-writer/backends/hwp/tests
python -m unittest discover -s .claude/skills/office-drm-bridge/tests
python .claude/skills/doc-writer/runtime/fake_write.py <명세.md> <결과.json> --dummy
```

템플릿 모델의 적용 범위와 가짜 쓰기 결과는 doc-writer의 현재 명세·보고를 따른다. 가짜 시험은 실제 앱·보호 환경의 저장·재열기·내용 대조를 대신하지 않는다.

## HWP 실측 드라이버

`doc-writer/backends/hwp/e2e/hwpx_drm_e2e.py`는 원본 불변·보호 저장·재열기·실행 후 파일 생성 위치를 확인하는 E1~E6 개발 실측 도구다. `tools/test_hwpx`를 복사하거나 그 안의 프로젝트 고정 배치를 실행할 필요가 없다. 실제 실행에는 현재 프로젝트의 `reference/template_backup/` 입력과 합성 `_drmtest/syn_fixture.hwpx` 등 실측 환경이 필요하다. `--help`로 프로젝트·한글 실행 파일 지정 방법을 확인한다. 일반 브리지 작업은 이 실측 도구를 자동 호출하지 않는다.

프로젝트 copy 설치에는 기존 tools 검사 호환을 위해 `tools/hwpx-drm/e2e/`에도 포함한다. 공용 설치·`--without-project-tools`에서는 스킬 안 드라이버를 사용한다. HWP 단위 검사는 드라이버를 import해 판정 함수를 확인하며 실제 앱을 실행하지 않는다. [최신 비교·검증](../../../../docs/office-drm-bridge-update-2026-10-31.md).
