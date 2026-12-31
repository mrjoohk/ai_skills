# Engineering pipeline manifest

Stage order, gates (G1–G4), user approvals and the way back after a failure are defined once, in the `work-cycle` skill's `references/steps.md` ("설계·구현 단계"). This manifest defines only how a stage is delegated: inputs, outputs, write scope and fan-out. Where the two differ, `steps.md` wins.

This detailed manifest applies only when the full engineering pipeline is selected. Reuse completed artifacts and already resolved user decisions. The main agent keeps task-specific ownership, runtime capacity and final acceptance responsibility.

There is no per-stage limit on the number of workers. Start every scope that is ready and independent, up to the capacity defined in `agent-executor`'s `references/reference.md` ("용량"). In a `fanout` block, `worker_writes` lists the only files a worker may change, and `main_writes` lists the shared files that the main agent alone writes from the returned results. With one worker or none, the same split applies: a report has one writer. Required human input is satisfied by existing explicit answers; ask only for still-material missing decisions.

Recoverable failures are triaged within scope. Pause dependent work on a failed required gate, continue independent work, and escalate only real missing information, authorization or external-state blockers. Persistent context/handoff files are used for resumable pipeline execution, not every ordinary request.

# agents.md — Core Engineering Pipeline Orchestration Manifest

> **Version:** 1.0-draft
> **Owner:** `agent-orchestration` skill (main agent가 이 파일을 로드)
> **Purpose:** 설계/구현 파이프라인의 모든 스킬을 Architect / Builder / Verifier 세 역할로 묶고,
> 각 서브에이전트의 입력·출력·권한·팬아웃·트리거 조건을 선언적으로 정의한다.
> 서브에이전트 호출 방식: main agent가 `steps.md`에서 다음 단계를 고르고, 이 파일의 해당 항목으로
> 스킬을 서브에이전트에 위임한다(human-in-loop 구간은 직접 실행). `downstream`은 산출물이 어디로 이어지는지의 참고다.

---

> **스킬 정본 위치:** 라이브러리 저장소의 `skills/<분류>/<스킬>/`. 분류·공용 스킬·설치 구성은 라이브러리 저장소의 `skills/pipelines.json`을 참조한다. 설치된 스킬에 그 catalog가 함께 배포된다고 가정하지 않는다. 아래 `<skill_dir>`는 해당 정본 또는 프로젝트에 설치된 스킬 폴더를 뜻한다.

## Global Config

```yaml
context_bundle: .pipeline/context.json
handoff_format: json-block-trailing     # 모든 서브는 stdout 끝에 JSON 블록을 남긴다
validator_contract:
  json_line_prefix: "RESULT_JSON="
  required_fields: [passed, findings]
failure_policy:
  default: main_triage_then_resume_or_escalate
  retry_limit: 2
logging:
  skill_handoffs: .pipeline/handoffs/<timestamp>_<skill>_<scope>.json   # 나눠 맡기지 않으면 scope 생략
  context_writer: main                  # .pipeline/context.json은 메인만 쓴다
```

---

## Roles

```yaml
roles:
  - id: architect
    description: "사용자 문제 → 기계 판독 가능한 설계 산출물 생성"
    write_scope: ["*.md", "rd/**", "docs/design/**"]
    can_fanout: false            # 기본적으로 단일 인스턴스, 일부 예외 있음
    human_in_loop_allowed: true

  - id: builder
    description: "설계 산출물 → 코드·문서·프롬프트 변환"
    write_scope: ["src/**", "tests/**", "docs/ai/**", "prompts/**", "reports/impl/**"]
    can_fanout: true
    human_in_loop_allowed: false

  - id: verifier
    description: "산출물 검증·리뷰·측정. 독립 컨텍스트로 실행"
    write_scope: ["reports/**", "review_docs/**", "evidence_pack/**", "results/**", ".pipeline/validations/**", "scripts/eval/**", "docs/uf_if_debug_map.md", ".github/**"]
    can_fanout: true
    human_in_loop_allowed: false
```

---

## Agents

### architect/req-elicitor

```yaml
skill: req-elicitor
role: architect
stage: "1-4"

inputs:
  required:
    - source: user_message            # 문제 서술(자연어)
  optional: []

outputs:
  files:
    - path: problem_statement.md
      kind: design
    - path: clarification_log.md
      kind: design
    - path: assumptions_and_constraints.md
      kind: design
    - path: requirements.md
      kind: design

human_in_loop:
  required: true      # Phase B는 메인이 판단하며, 사용자에게 묻는 단계는 조건부
  phases: ["Phase B — Clarification", "마감 — 요구사항과 합격 기준 승인"]
  protocol: |
    1. 메인이 Phase A 결과와 요청·대화·프로젝트에 이미 있는 답을 확인한다.
    2. req-elicitor Phase B에 따라 범위·수락 기준·권한·후속 작업에 영향을 주는 미확정 사항만 묻는다. 해당 사항이 없으면 Phase C–E로 진행한다.
    3. 가장 영향이 큰 질문에 잠정 해석과 그 해석이 바꾸는 결정을 붙여 확인한다. 질문이 앞선 답에 의존하면 한 번에 하나씩 묻고, 독립적인 필수 질문은 묶을 수 있다.
    4. 확인된 답과 출처를 clarification_log.md에 기록한다. 필요한 답을 기다리는 동안에는 그 답에 의존하는 작업만 보류한다.

execution_modes:
  - phase_a_only
  - phase_cde_after_clarification
  - full             # 메인이 직접 실행하거나 사용자에게 물을 필수 결정이 없을 때

fanout: none

validator:
  script: "<skill_dir>/scripts/validate_requirements.py"
  args: ["requirements.md"]

downstream:
  - next: architect/if-designer
    when: "handed-off REQs are complete, validated, and pass Gate G1"
```

---

### architect/if-designer

```yaml
skill: if-designer
role: architect
stage: "5-6"

inputs:
  required:
    - path: requirements.md
      producer: req-elicitor
  optional: []

outputs:
  files:
    - path: if_list.md
      kind: design
    - path: if_decomposition.md
      kind: design

human_in_loop:
  required: true
  phases: ["마감 — IF 경계 승인"]

fanout: none

validator:
  script: "<skill_dir>/scripts/validate_if_design.py"
  args: ["if_list.md", "if_decomposition.md"]

downstream:
  - next: architect/uf-designer
    when: "status == COMPLETE"
```

---

### architect/uf-designer

```yaml
skill: uf-designer
role: architect
stage: "7"

inputs:
  required:
    - path: if_decomposition.md
      producer: if-designer
  optional:
    - path: if_list.md
      producer: if-designer

outputs:
  files:
    - path: uf.md
      kind: design
    - path: uf_if_coverage_review.md   # Gate G2
      kind: report

human_in_loop:
  required: false

fanout: none

validator:
  script: "<skill_dir>/scripts/validate_uf_design.py"
  args: ["uf.md"]

downstream:
  - next: verifier/uf-chain-validator
    when: "status == COMPLETE"
```

---

### verifier/uf-chain-validator

```yaml
skill: uf-chain-validator
role: verifier
stage: "7.5"

inputs:
  required:
    - path: uf.md
      producer: uf-designer
    - path: if_list.md
      producer: if-designer
    - path: uf_if_coverage_review.md
      producer: uf-designer
  optional:
    - path: src/uf/
      producer: uf-implementor        # 구현 이후 재실행 시 쓰임
    - path: tests/
      producer: uf-implementor

outputs:
  files:
    - path: reports/validation/uf_chain_<timestamp>.md
      kind: report

human_in_loop:
  required: false

fanout: none

gate: true        # FAIL이면 다음 단계로 진행 불가

downstream:
  - next: builder/uf-implementor
    when: "status == COMPLETE && validator.passed"
  - next: architect/uf-designer            # 커버리지 갭 시 반복
    when: "validator.findings.has('UNCOVERED')"
  - next: architect/if-designer
    when: "validator.findings.has('REDUNDANT_IF')"
```

---

### architect/eval-planner

```yaml
skill: eval-planner
role: architect
stage: "8-plan"

inputs:
  required:
    - path: uf.md
      producer: uf-designer
  optional:
    - path: requirements.md
    - path: if_list.md

outputs:
  files:
    - path: evaluation_plan.md
      kind: design

human_in_loop:
  required: true
  phases: ["Step 3 — Threshold Target 확정"]
  protocol: |
    Baseline/Stretch는 자동, Target은 사용자 확인 질문으로 승격.
    서브는 Target 미지정 상태로 "[NOTE: confirm]" 플레이스홀더를 두고 종료.
    main agent가 질문 후 파일을 인플레이스 편집.

fanout: none

validator:
  script: "<skill_dir>/scripts/validate_eval_plan.py"

downstream:
  - next: builder/uf-implementor      # 병렬 브랜치
    when: "status == COMPLETE"
  - next: verifier/exp-runner         # 통합 이후 (Gate G3)
    when: "builder.if-integrator.status == COMPLETE"
```

---

### builder/uf-implementor

```yaml
skill: uf-implementor
role: builder
stage: "impl"

inputs:
  required:
    - path: uf.md
      producer: uf-designer
    - path: uf_if_coverage_review.md   # Gate G2
      producer: uf-designer
  optional:
    - path: requirements.md

outputs:
  files:
    - path: src/uf/<module>.py
      kind: code
      scope_var: <module>
    - path: tests/unit/test_<module>.py
      kind: test
      scope_var: <module>
    - path: reports/impl/uf_impl_report_<timestamp>.md
      kind: report

human_in_loop:
  required: false

fanout:
  strategy: per-if
  scope_key: parent_if
  before_dispatch: |
    메인이 UF마다 <module>을 정해 겹치지 않게 나눈다. 여러 IF가 함께 쓰는 모듈은 한 worker에게 맡기고,
    그 모듈에 의존하는 worker는 수락 뒤에 시작한다.
  worker_writes: ["src/uf/<module>.py", "tests/unit/test_<module>.py"]    # 자기에게 배정된 <module>만
  main_writes: ["reports/impl/uf_impl_report_<timestamp>.md", "__init__.py", "conftest.py", "공용 설정·의존성 파일"]
  merge_protocol: |
    worker는 보고서 표의 자기 행과 확인한 입출력 연결을 반환한다. 메인이 보고서 하나로 합치고 worker 사이의 연결을 확인한다.

validator:
  script: "<skill_dir>/scripts/validate_uf_impl.py"
  args: ["<project_root>"]

downstream:
  - next: verifier/code-reviewer
    when: "status == COMPLETE"
  - next: builder/if-integrator
    when: "verifier/code-reviewer.status == COMPLETE && no_critical"
```

---

### builder/if-integrator

```yaml
skill: if-integrator
role: builder
stage: "integrate"

inputs:
  required:
    - path: if_list.md
      producer: if-designer
    - path: if_decomposition.md
      producer: if-designer
    - path: src/uf/
      producer: uf-implementor
  optional:
    - path: uf_if_coverage_review.md
    - path: reports/impl/uf_impl_report_*.md

outputs:
  files:
    - path: src/if/<module>.py
      kind: code
    - path: tests/integration/test_<module>.py
      kind: test
    - path: reports/impl/if_integration_report_<timestamp>.md
      kind: report

human_in_loop:
  required: false

fanout:
  strategy: per-if
  scope_key: IF-ID
  before_dispatch: |
    메인이 IF마다 <module>을 정해 겹치지 않게 나눈다. 다른 IF의 결과를 쓰는 IF는 그 IF가 수락된 뒤 시작한다.
  worker_writes: ["src/if/<module>.py", "tests/integration/test_<module>.py"]    # 자기에게 배정된 <module>만, src/uf/는 읽기 전용
  main_writes: ["reports/impl/if_integration_report_<timestamp>.md", "__init__.py", "conftest.py", "공용 설정·의존성 파일"]
  merge_protocol: |
    worker는 보고서 표의 자기 행을 반환하고 UF 결함은 고치지 않고 보고한다. 메인이 모든 IF를 보고서 하나에 담고
    G3을 판정한다. 뒤 단계는 가장 최근 보고서만 읽으므로 IF별로 나눠 쓰면 앞선 PARTIAL이 가려진다.

downstream:
  - next: verifier/code-reviewer
    when: "status == COMPLETE"
  - next: verifier/uf-chain-validator
    when: "verifier/code-reviewer.status == COMPLETE && no_critical"
  - next: verifier/exp-runner
    when: "Gate G3 passed && evaluation_plan.md exists"
  - next: verifier/uf-if-debug-mapper
    when: "report has INTERFACE_ERROR or PARTIAL"
```

---

### verifier/code-reviewer

```yaml
skill: code-reviewer
role: verifier
stage: "review"

inputs:
  required:
    - path: src/**
      producer: uf-implementor | if-integrator
  optional:
    - path: uf.md
    - path: docs/ai/tasks/*.md
    - path: requirements.md

outputs:
  files:
    - path: reports/review/review_report.md    # cursor-task-formatter Mode B가 읽는 고정 이름
      kind: report

human_in_loop:
  required: false

fanout:
  strategy: per-file            # 작은 파일은 묶고, 서로 호출하는 파일은 한 worker에게 준다
  worker_writes: []             # 읽기 전용
  main_writes: ["reports/review/review_report.md"]
  merge_protocol: |
    worker는 FINDING-<FILE>-<N> 번호로 지적을 반환한다.
    메인이 근거를 확인해 중복을 합치고 severity 순서로 보고서 하나에 쓴다.

downstream:
  - next: builder/uf-implementor           # 통합 코드의 지적이면 builder/if-integrator
    when: "findings.length > 0 && implemented in this pipeline"
  - next: builder/cursor-task-formatter
    when: "findings.length > 0 && implemented by an external coding agent"
  - next: architect/eval-planner
    when: "findings.length == 0 && evaluation_plan.md not exists"
```

---

### verifier/exp-runner

```yaml
skill: exp-runner
role: verifier
stage: "8-exp"

inputs:
  required:
    - path: evaluation_plan.md
      producer: eval-planner
    - path: reports/impl/if_integration_report_*.md   # Gate G3
      producer: if-integrator

outputs:
  files:
    - path: evidence_pack/runs.yaml
      kind: report
    - path: evidence_pack/env.yaml
      kind: report
    - path: results/<exp_id>/
      kind: data

human_in_loop:
  required: true
  phases: ["사전 등록 — 결과로 무엇을 정하는 실험일 때"]

fanout: none        # GPU와 긴 CPU 실행은 resource-lease 예약을 거친다

downstream:
  - next: verifier/eval-runner
    when: "status == COMPLETE"
```

---

### verifier/eval-runner

```yaml
skill: eval-runner
role: verifier
stage: "8-run"

inputs:
  required:
    - path: evaluation_plan.md
      producer: eval-planner
    - path: evidence_pack/runs.yaml
      producer: exp-runner
    - path: results/
      producer: exp-runner
  optional:
    - experiment_data: paths or inline     # 계획 없는 실행은 UNPLANNED로 표시한다

outputs:
  files:
    - path: scripts/eval/<task>_eval.py
      kind: code
    - path: reports/eval/<task>_<timestamp>.md
      kind: report
    - path: evidence_pack/metrics.yaml
      kind: report

human_in_loop:
  required: false

fanout:
  strategy: per-task           # evaluation_plan.md 내 task별
  worker_writes: ["scripts/eval/<task>_eval.py", "reports/eval/<task>_<timestamp>.md"]    # 자기 <task>만
  main_writes: ["evidence_pack/metrics.yaml"]
  merge_protocol: |
    worker는 metrics.yaml에 들어갈 자기 지표 항목을 반환한다. 메인이 보고서와 값을 대조해 한 번에 쓴다.

gate: true

downstream:
  - next: verifier/ci-evidence-automation
    when: "status == COMPLETE"
  - next: verifier/uf-if-debug-mapper
    when: "approved target not met"
  - next: project-summarizer
    when: "all upstream COMPLETE"
```

---

### builder/repo-doc-writer

```yaml
skill: repo-doc-writer
role: builder
stage: "docs"

inputs:
  required:
    - path: uf.md
      producer: uf-designer
  optional:
    - path: requirements.md
    - path: if_list.md
    - path: if_decomposition.md

outputs:
  files:
    - path: docs/ai/overview.md
      kind: docs
    - path: docs/ai/architecture.md
      kind: docs
    - path: docs/ai/tasks/<UF_ID>.md
      kind: docs

human_in_loop:
  required: false

fanout:
  strategy: per-uf              # UF 하나가 작으면 여러 UF를 한 worker에게 묶는다
  scope_key: UF_ID
  worker_writes: ["docs/ai/tasks/<UF_ID>.md"]    # 자기 <UF_ID>만
  main_writes: ["docs/ai/overview.md", "docs/ai/architecture.md"]
  merge_protocol: |
    메인이 overview와 architecture를 먼저 확정해 입력으로 준다. worker는 고칠 점을 발견하면 반환한다.

validator:
  script: "<skill_dir>/scripts/validate_docs.sh"

# 병렬 브랜치: 파이프라인 아무 시점에서 설계 산출물이 갖춰지면 실행 가능
trigger:
  when: "uf.md exists"
  priority: background

downstream:
  - next: builder/cursor-task-formatter
    when: "status == COMPLETE && config.run_cursor_integration"
```

---

### builder/cursor-task-formatter

```yaml
skill: cursor-task-formatter
role: builder
stage: "prompt"

modes:
  - id: A_implement
    inputs:
      required:
        - path: uf.md | docs/ai/tasks/*.md
    fanout:
      strategy: per-uf
      worker_writes: ["prompts/cursor/<mode>_<id>.md"]    # 자기 <id>만
      main_writes: []
  - id: B_fix
    inputs:
      required:
        - path: reports/review/*.md
          producer: code-reviewer
    fanout:
      strategy: per-finding
      worker_writes: ["prompts/cursor/<mode>_<id>.md"]    # 자기 <id>만
      main_writes: []

outputs:
  files:
    - path: prompts/cursor/<mode>_<id>.md
      kind: prompt

human_in_loop:
  required: false

# 터미널 스킬 — 사용자가 Cursor로 가져감
downstream: []
```

---

### verifier/uf-if-debug-mapper

```yaml
skill: uf-if-debug-mapper
role: verifier
stage: "debug"

inputs:
  required:
    - path: uf.md
    - path: if_list.md
  optional:
    - path: src/
    - error_logs: inline or path

outputs:
  files:
    - path: docs/uf_if_debug_map.md
      kind: docs

human_in_loop:
  required: false

# 트리거 조건이 특수: 사용자 요청 또는 CI 실패 시
trigger:
  when: "user_request || ci.failure || verifier/eval-runner.status == FAIL"

fanout: none

downstream: []
```

---

### verifier/ci-evidence-automation

```yaml
skill: ci-evidence-automation
role: verifier
stage: "ci"

inputs:
  required:
    - path: evidence_pack/metrics.yaml
      producer: eval-runner
    - path: reports/eval/*.md
  optional:
    - path: reports/review/*.md

outputs:
  files:
    - path: evidence_pack/
      kind: report
    - path: .github/coverage_gate.yml
      kind: config

human_in_loop:
  required: false

trigger:
  when: "verifier/eval-runner.status == COMPLETE"

downstream:
  - next: project-summarizer
    when: "all pipeline stages logged"
```

---

### project-summarizer

```yaml
skill: project-summarizer
role: meta        # 어느 역할에도 속하지 않는 종결 스킬
stage: "end"

inputs:
  required:
    - path: .pipeline/context.json
  optional:
    - path: .pipeline/handoffs/*.json
    - path: reports/**

outputs:
  files:
    - path: project_summary.md
      kind: docs

trigger:
  when: "user_request || pipeline_end"

fanout: none
downstream: []
```

---

### verifier/fresh-eyes-auditor

```yaml
skill: fresh-eyes-auditor
role: verifier
stage: "audit"
hook_after: [architect/req-elicitor, architect/uf-designer]

inputs:
  required:
    - path: rd/**        # 감사할 단계의 산출물만. 세션의 해석은 넘기지 않는다

outputs:
  files:
    - path: review_docs/<timestamp>_fresh_eyes_audit.md
      kind: report

human_in_loop:
  required: false

fanout: none        # 자문 결과이며, 채택과 수정 배정은 메인이 한다
```

---

## Optional Domain Auditors (조건부 훅)

도메인별로 파이프라인 각 단계 산출물에 오버레이되는 verifier들.
`context.json.config.project_type`에 따라 활성화.

```yaml
domain_auditors:
  - skill: gpu-hpc-guard
    role: verifier
    activate_when: "project_type in ['ml', 'simulation', 'hpc']"
    hook_after: [builder/uf-implementor, builder/if-integrator]
    outputs:
      files:
        - path: reports/audit/gpu_<timestamp>.md

  - skill: sim-physics-auditor
    role: verifier
    activate_when: "project_type == 'simulation'"
    hook_after: [architect/uf-designer, builder/uf-implementor]
    outputs:
      files:
        - path: reports/audit/physics_<timestamp>.md

  - skill: rag-data-quality
    role: verifier
    activate_when: "project_type == 'rag'"
    hook_after: [builder/uf-implementor]
    outputs:
      files:
        - path: reports/audit/rag_<timestamp>.md
```

---

## Skill-to-File Mapping Reference

| 스킬 | 역할 | 읽는 파일 | 쓰는 파일 |
|---|---|---|---|
| req-elicitor | architect | (user) | problem_statement.md, clarification_log.md, assumptions_and_constraints.md, requirements.md |
| if-designer | architect | requirements.md | if_list.md, if_decomposition.md |
| uf-designer | architect | if_decomposition.md, (if_list.md) | uf.md, uf_if_coverage_review.md |
| uf-chain-validator | verifier | uf.md, if_list.md, uf_if_coverage_review.md, src/, tests/ | reports/validation/uf_chain_*.md |
| fresh-eyes-auditor | verifier | 감사할 단계의 rd/ 산출물 | review_docs/*_fresh_eyes_audit.md |
| eval-planner | architect | uf.md, (requirements.md) | evaluation_plan.md |
| uf-implementor | builder | uf.md, uf_if_coverage_review.md | src/uf/**, tests/unit/**, reports/impl/uf_impl_report_*.md |
| if-integrator | builder | if_list.md, if_decomposition.md, src/uf/ | src/if/**, tests/integration/**, reports/impl/if_integration_report_*.md |
| code-reviewer | verifier | src/**, uf.md | reports/review/review_report.md |
| exp-runner | verifier | evaluation_plan.md, if_integration_report_*.md, 실행 진입점 | evidence_pack/runs.yaml, evidence_pack/env.yaml, results/** |
| eval-runner | verifier | evaluation_plan.md, evidence_pack/runs.yaml, results/ | scripts/eval/**, reports/eval/**, evidence_pack/metrics.yaml |
| repo-doc-writer | builder | requirements.md, if_list.md, if_decomposition.md, uf.md | docs/ai/overview.md, docs/ai/architecture.md, docs/ai/tasks/*.md |
| cursor-task-formatter | builder | uf.md or reports/review/*.md | prompts/cursor/*.md |
| uf-if-debug-mapper | verifier | uf.md, if_list.md, src/ | docs/uf_if_debug_map.md |
| ci-evidence-automation | verifier | evidence_pack/, reports/** | evidence_pack/**, .github/** |
| project-summarizer | meta | .pipeline/**, reports/** | project_summary.md |

---

## 사용 예시 (메인에이전트의 라우팅 의사코드)

```python
# Pseudo-code; agent-orchestration 스킬이 내부적으로 수행
def orchestrate(selected_manifest_path):
    manifest = load(selected_manifest_path)  # explicitly selected engineering manifest
    ctx = load(".pipeline/context.json")

    while True:
        next_agent = pick_next(manifest, ctx)
        if not next_agent:
            break

        if next_agent.human_in_loop.required:
            main_agent_handle_inline(next_agent)
        else:
            if next_agent.fanout.strategy != "none":
                waiting = split_scope(ctx, next_agent.fanout)   # 쓰기 범위가 겹치지 않는 조각
                running, accepted = [], []
                while waiting or running:
                    # 입력이 수락된 조각을 용량만큼 시작하고, 자리가 나면 다음 것을 잇는다
                    while has_capacity(running) and (scope := take_ready(waiting, accepted)):
                        running.append(spawn(next_agent, scope=scope))
                    if not running:
                        break                                   # 남은 조각은 막힌 이유와 함께 보고
                    done = wait_any(running)                    # 멈춘 worker 처리는 agent-executor
                    running.remove(done)
                    if accept(done):                            # 실제 변경과 검사를 메인이 확인
                        accepted.append(done)
                    else:
                        triage(done, waiting)                   # 고쳐서 다시 넣거나 막힘으로 기록
                # 공용 파일(main_writes)은 여기서 메인이 한 번만 쓴다
                handoff = main_merge(accepted, waiting, next_agent.fanout)
            else:
                handoff = spawn(next_agent)

        validate_and_update_context(handoff, ctx)
        persist(ctx)
```

---

**TODO (v1.1 후속):**

- `include:` 지시자 도입 — 역할별 `.pipeline/agents/<role>.md`로 분할
- `resume_token` 기반 중단 지점 재개 규격
- 서브에이전트 권한 강제(쓰기 스코프 샌드박싱) — 현재는 문서적 선언만
