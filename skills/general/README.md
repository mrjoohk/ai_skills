# 범용 문서화·PC 자원·작업 마감

project-summarizer로 프로젝트의 결정·구현·검증·남은 과제를 요약한다. resource-lease로 한 PC의 GPU·긴 CPU 작업을 세션·프로젝트끼리 예약해 나눠 쓴다(정책은 작업공간 루트의 `resource_lease.toml`). work-cycle로 작업 한 단위의 검사·인계 기록·비밀정보 확인·커밋·push·다음 항목 제안을 질문 한 번으로 묶는다(승인 방식은 프로젝트의 PROJECT_RULES.md). obscura-browser는 에이전트가 웹페이지를 다룰 때 먼저 쓰는 브라우저다(PC마다 설치).

이 폴더의 스킬만 이곳에 보관한다. 다른 파이프라인과 공유하는 스킬은 복제하지 않고 참조한다.

| 스킬 | 정본 |
|---|---|
| project-summarizer | [project-summarizer/SKILL.md](project-summarizer/SKILL.md) |
| resource-lease | [resource-lease/SKILL.md](resource-lease/SKILL.md) |
| work-cycle | [work-cycle/SKILL.md](work-cycle/SKILL.md) |
| obscura-browser | [obscura-browser/SKILL.md](obscura-browser/SKILL.md) |

[전체 스킬 목록](../../docs/skill-catalog.md) · [파이프라인 설치 정의](../pipelines.json)
