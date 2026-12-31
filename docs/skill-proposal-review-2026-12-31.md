# 다른 PC의 스킬 개선안 검토 — 2026-12-31

대상: `skill_improvement_proposal_2026-12-30.md`(다른 PC에서 2026-11-28~12-30의 세션 24개, 요청 527건을 분석). 그 개선안의 기준은 `6860fe6`이라 이후에 이 저장소에 들어온 `work-cycle`, 공통 규칙 v5, 자원 예약 확장을 보지 못했다.

두 PC의 분석이 따로 나왔는데도 겹치는 결론이 많다: 짧은 "커밋하고 다음 단계" 지시의 반복, 영어로 끝나는 요약, 너무 커진 규칙·인계 파일, 멈춘 작업을 늦게 알아차림.

## 판정

| 제안 | 판정 | 이유와 할 일 |
|---|---|---|
| 6.1 등록 복구 | **그 PC에서 바로** | 도구는 이미 있다. 저장소를 받은 뒤 `setup_shared_skills.py --dry-run` → 실행 → `--check`. 이 PC는 누락 0개다. `resource_lease.toml`은 PC마다 값이 달라 그 PC에서 새로 만든다 |
| 6.2-1 한국어 규칙 | 이미 반영 | GLOBAL_RULES "Language" |
| 6.2-2 멈춤 확인 | **반영 권장**(한 줄) | `resource-lease`의 `--watch`로 도구는 생겼다. 공통 규칙에는 "끝나기만 기다리지 않는다"가 없다 |
| 6.2-3 Windows 함정 | **반영 권장**(일부) | 인코딩·셸은 있다. `find` 혼동, exFAT 이름 바꾸기 실패, 공유 git index는 없다. 특히 마지막은 `work-cycle`에 "경로를 지정해 커밋하고 stage에 남의 파일이 있는지 본다"로 넣는다 |
| 6.3 `stage-runner` | **새로 만들지 말고 `work-cycle` 보강** | "커밋하고 다음 단계"(약 90건)는 `work-cycle`이 이미 맡는다. 새로 필요한 것은 중단된 곳 찾기(14건), 같은 종류 묶어 하기(약 20건), 설계 단계 순서표다. 스킬 둘이 같은 지시에 반응하면 어느 쪽이 켜질지 불분명해진다 |
| 6.4 `release-package` | **채택, 그 PC에서 설계** | 이 저장소에 없는 영역이고 사고가 구체적이다. 대상 프로젝트(PFD, hmumt_scheduler, hqsUI)가 이 PC에 없어 여기서는 검증할 수 없다 |
| 6.5 `context-engineering` 보강 | **채택** | 규칙 파일 131 KB는 읽을 때마다 비용이 든다. 인계 문서용으로 만든 [나누는 절차](../skills/general/project-summarizer/references/handoff.md)를 규칙 파일에도 쓰고, `cycle_check.py`가 30 KB 초과를 알리게 한다 |
| 6.6 `ui-feedback` | 보류 | 재작업 근거가 한 프로젝트(PFD)뿐이다. 먼저 그 프로젝트의 `PROJECT_RULES.md`에 요소별 표를 두고 써 본다 |
| 6.7 `interface-change` | 보류, 기존 스킬에 | `icd-writer`(문서)와 `sim-physics-auditor`(부호·단위·좌표)가 나눠 맡고 있다. ICD 버전 차이 → 영향 모듈 절차만 `icd-writer`에 더하는 편이 작다 |

## 이 저장소에 반영한 것 (2026-12-31)

| 제안 | 반영 |
|---|---|
| 6.2-2 | GLOBAL_RULES v7: 끝나기만 기다리지 않고 진행 신호를 확인한다 |
| 6.2-3 | GLOBAL_RULES v7: `find` 혼동, exFAT 이름 바꾸기, 공유 git index. `work-cycle`: 경로를 지정한 커밋, `cycle_check.py`의 `STAGED` 표시 |
| 6.3 | `work-cycle`의 [steps.md](../skills/general/work-cycle/references/steps.md): 끊긴 곳 찾기, 같은 종류 묶기, 설계·구현 단계 |
| 6.5 | `context-engineering`의 [split-rules.md](../skills/engineering_pipeline/context-engineering/references/split-rules.md), `cycle_check.py`의 30 KB 초과 `RULES` 경고 |

남은 것: 6.1 등록 복구와 디스크 이벤트 확인, 6.4 `release-package`는 그 PC에서 한다. 6.6, 6.7은 보류다.

## 개선안에서 다시 확인할 것

- **Codex 스킬 누락:** 이 저장소의 설정기는 Codex용 링크를 `~/.codex/skills`가 아니라 `~/.agents/skills`에 만든다. 그 폴더를 보고 다시 판단한다.
- **파일 열기 1초, 2시간 멈춘 시험:** 보안 프로그램으로 추정했지만 확인되지 않았다. 이 PC에서도 명령이 이유 없이 멈췄는데 원인은 디스크 오류였다. 시스템 이벤트 로그에서 `disk` 153·7·51과 `storahci` 129를 먼저 본다.
- **자동 커밋:** 허용 여부는 새 설정을 만들 필요 없이 각 프로젝트 `PROJECT_RULES.md`의 `commit: auto`로 정한다. RADAR는 "요청할 때만"이므로 `ask`로 둔다.

## 권하는 순서

1. 그 PC: 저장소 받기 → 등록 복구 → 디스크 이벤트 확인.
2. 이 저장소: 공통 규칙 두 줄, `work-cycle` 보강(재개·묶음·공유 index), 규칙 파일 크기 경고와 나누는 절차. **반영함.**
3. 그 PC: `release-package`를 실제 배포 한 건으로 설계하고 시험.
4. 한 달 쓴 뒤 `ui-feedback`, `interface-change`를 다시 판단한다.
