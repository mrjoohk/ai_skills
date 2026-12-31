# General Skills — 스킬 연동 사용 매뉴얼

> 저장소 위치: 스킬 정본은 [`skills/`](../../skills/), 전체 목록은 [스킬 목록](../skill-catalog.md), 새 프로젝트 규칙·도구는 [프로젝트 템플릿](../../templates/project/)을 참조합니다. 이 문서의 분류명은 폴더 사본이 아닌 사용 흐름을 뜻합니다.

> **디렉토리 목적:** 특정 파이프라인에 종속되지 않고, 어떤 프로젝트나 작업 흐름에서도
> 독립적으로 사용할 수 있는 범용 스킬 묶음.

---

## 포함 스킬 목록

| 스킬 | 역할 | 주요 출력 |
|------|------|-----------|
| `project-summarizer` | 프로젝트 요약 생성/갱신, 길어진 인계 문서 나누기, 진척 막대 | `project_summary.md`, `rd/HANDOFF.md`, `rd/history/` |
| [`resource-lease`](../../skills/general/resource-lease/SKILL.md) | 세션·프로젝트가 함께 쓰는 PC의 GPU·긴 CPU 작업 예약, 시작 전 확인, 멈춤 표시, 끊긴 작업 찾기 | 예약 파일·기록 |
| [`work-cycle`](../../skills/general/work-cycle/SKILL.md) | 작업 한 단위의 검사·인계 기록·커밋·push·다음 항목을 질문 한 번으로 묶기, 끊긴 작업 재개, 같은 종류 묶어 하기 | 갱신된 `rd/HANDOFF.md`, 커밋 |
| [`obscura-browser`](../../skills/general/obscura-browser/SKILL.md) | 에이전트 기본 브라우저: 웹페이지 읽기·추출·조작 | 추출한 글, 스크린샷 |

---

## project-summarizer

### 역할

프로젝트의 설계 결정, 구현 흐름, 발생 이슈와 해결 방법, 개선점을 5분 안에 파악할 수 있도록
**핵심만 압축**한 요약 문서를 만든다. 신규 생성과 누적 업데이트 모두 지원한다.

---

### 단독 사용 흐름

```
[프로젝트 대화 히스토리 + 설계/구현 산출물]
    ↓
project-summarizer 실행
    ↓
project_summary.md 생성 또는 갱신
```

---

### 트리거 예시

- "프로젝트 정리해줘", "지금까지 한 일 요약해줘"
- "project summary 만들어줘", "project_summary 업데이트"
- "회고 문서 만들어줘", "인수인계 자료 작성"
- "개발 과정 문서화해줘", "스프린트 회고 정리해줘"

---

### 주요 입력 소스 (우선순위 순)

1. **현재 대화 히스토리** — 작업 흐름, 결정 사항, 오류·해결책
2. **기존 설계 산출물** — `requirements.md`, `uf.md`, `if_list.md`
3. **기존 `project_summary.md`** — 있으면 반드시 먼저 읽어 병합
4. **작업 로그 파일** — `logs/files.jsonl` 등

---

### 출력 구조 (`project_summary.md`)

```
# 프로젝트명

## 1. 프로젝트 개요
## 2. 설계 결정 사항
## 3. 구현 흐름
## 4. 주요 이슈 & 해결
## 5. 개선점 & 다음 단계
```

---

### 다른 파이프라인과의 연계

`project-summarizer`는 단독 사용 외에도 아래 파이프라인의 **마지막 단계**로 자연스럽게 연계된다.

| 파이프라인 | 연계 시점 |
|-----------|-----------|
| `core-engineering_pipeline_skills` | CI 구성 완료 후, 프로젝트 마무리 시 |
| `req_impl_review_pipeline_skills` | 코드 리뷰 & 수정 사이클 완료 후 |
| `proposal_skills` | 제안서 전체 섹션 완성 후 |

각 파이프라인의 세부 연계 방법은 [Engineering](Engineering_MANUAL.md), [구현·리뷰](Pipeline_MANUAL.md), [제안서](proposal_skills.md) 매뉴얼을 참조한다.

---

### 주의사항

- 기존 `project_summary.md`가 있을 때는 내용을 덮어쓰지 않고 **병합·갱신**한다.
- 과도한 분량보다 **핵심 압축**이 목표다. 읽는 사람이 5분 안에 전체 흐름을 파악할 수 있어야 한다.
- 프로젝트 중간에도 실행하여 누적 업데이트하는 것을 권장한다.
