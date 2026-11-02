# vendor — 팀 고정 PlantUML

- `plantuml-1.2022.12.jar` — PlantUML 1.2022.12 (GPL 배포판, npm `node-plantuml-latest@2.4.0` 의 `vendor/plantuml.jar`).
  SHA-256 `9014a0fb014fae37584edf1f4271b5f947b60376ba9a95546eb97e82f3b97f2f` — `plantuml_backend.py` 가 render·doctor 때마다 대조한다.
- Windows 에서는 jar 안의 Graphviz dot 2.44.1 을 쓴다(따로 설치하지 않는다).
- 설치: 스킬과 함께 `.claude/skills/sdd-uml/backends/plantuml/vendor/` 로 복사된다(스킬 하나로 돈다 — 브리지 워커도 이 jar 를 쓴다).
- 바꾸려면 `../scripts/plantuml_backend.py` 의 `JAR_NAME`·`JAR_VERSION`·`JAR_SHA256`·`DOT_VERSION_PIN` 을 함께 바꾸고 샘플을 다시 그려
  눈으로 대조한다(`../references/env.md`).
- 라이선스: PlantUML 은 GPL(이 jar 는 GPL 판) — 그린 그림(출력물)에는 제약이 없다.
