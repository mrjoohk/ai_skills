---
name: exp-runner
description: >
  Executes experiments defined in rd/evaluation_plan.md and produces the raw result
  data + provenance records that eval-runner consumes. Fills the pipeline gap between
  eval-planner (plan) and eval-runner (metric computation): fixes seeds and environment,
  runs training/inference/simulation commands per scenario, and writes
  evidence_pack/runs.yaml, evidence_pack/env.yaml, and results/{exp_id}/ outputs.
  Trigger when the user says "실험 돌려줘", "실험 실행", "run experiments",
  "execute the evaluation plan", "베이스라인 돌려줘", "학습 실행하고 기록해줘",
  "사전 등록", "고정하고 실행", "preregister",
  or when evaluation_plan.md exists but no experiment results/runs.yaml exist yet.
  Also trigger before eval-runner when the user asks to compare models but no
  result data has been produced.
---

# Exp-Runner — Experiment Execution & Provenance

Fills the Stage 8 execution gap: `eval-planner` designs the plan, **exp-runner runs it**,
`eval-runner` computes metrics from what exp-runner recorded.

```
eval-planner            exp-runner                       eval-runner
rd/evaluation_plan.md → [실행: 시드·환경 고정, 시나리오별 실행] → evidence_pack/runs.yaml
                        results/<exp_id>/                        + results/ → metrics
```

Without this skill, "Experiment result data" (eval-runner's input) has no producer and
reproducibility rules (same dataset/split/seed) have no enforcer.

---

## Inputs

- `rd/evaluation_plan.md` — **required** (Gate: if missing, stop and run `eval-planner` first; ad-hoc runs without a plan belong to eval-runner's UNPLANNED mode, not here)
- Runnable entry points: `src/if/*.py` (if-integrator output) or user-specified train/infer scripts
- Dataset paths + split definitions (from the plan's Benchmark Dataset section; ask only if absent)
- Hardware/session constraints (optional; merge from `rd/domain_metrics.md` if present)

**Entry gate (G3 pass-through):** if `reports/impl/if_integration_report_*.md` shows
`INTERFACE_ERROR` or `PARTIAL`, stop — running experiments on a broken integration
wastes compute and produces misleading evidence. Route to `uf-if-debug-mapper`.

---

## Execution Steps

### Step 1 — Derive Run Matrix from the Plan
- Parse `rd/evaluation_plan.md`: tasks, datasets/splits, experiments to compare (Baseline / Proposed / ablations)
- Assign run IDs: `Exp-01`, `Exp-02`, … (one row per experiment × dataset × seed)
- Fix seeds explicitly (default: 3 seeds unless the plan states otherwise); identical dataset/split/seed across compared experiments is **mandatory**

### Step 2 — Freeze Environment
Record before any run into `evidence_pack/env.yaml`:
- python/library versions (`pip freeze` relevant subset), CUDA/driver if GPU
- hardware (GPU model, VRAM, CPU, RAM), OS
- `commit_sha` of the code under test (fail with a warning if the working tree is dirty — note `dirty: true`)

### Step 2b — Preregister (when the result will decide something)

Use it for a run whose outcome accepts or rejects a candidate, opens a blind or held-out set, or cannot
be repeated cheaply; also when the project already works this way. Skip it for smoke tests and
exploration, and say that such results are exploratory.

`P` is `python -B <this skill>/scripts/prereg.py`; run it in the project folder. One JSON file per
decision, e.g. `reports/experiments/<name>/preregistration.json`.

1. `P init <file> --question "..."`, then fill every `TODO`: metric, unit of analysis, decision rule with
   the name of each outcome (including "undecided"), stop rules, cost, known limits. State whether results
   on the same data were already seen.
2. `P add <file> --code <run script and the modules it uses> --data <scene lists, weights, inputs> --output <result folder>`.
   Do not start the run or look at any result of it before step 4.
3. Show the user the question, decision rule, cost and limits, and ask once: fix and run?
4. On approval, and only then: `P fix <file> --by "<the user's own words>"`, `P check <file> --before-run`,
   then the run. "고정하고 실행" approves both; "다음 단계" does not. Extra cost (downloads, paid or
   subscription usage) needs to have been in what they approved.
5. `P check <file>` again before reading the results, and report against the fixed rule, not a new one.

If `check` fails, stop. Do not edit the fixed file or its hashes to make it pass. A needed change is a
recorded deviation the user approved (`P deviate <file> --path ... --why ... --by "..."`) made before any
result was seen; after that point write a new preregistration and call it a second look at the same data.
Moving or renaming a pinned file also breaks the check. A project with its own checker keeps using it.

### Step 3 — Execute Runs
For each run in the matrix:
- Launch via `mcp.shell`/Bash with the fixed seed and config; capture stdout/stderr to `results/<exp_id>/log.txt`
- Save raw outputs (predictions, checkpoints, sim traces) under `results/<exp_id>/`
- On failure: record `status: FAILED` with the error tail — never silently drop a run
- GPU runs and CPU runs over a minute go through `resource-lease`; for long ones add `--need`, `--need-free`,
  `--watch` and `--resume` so that a stalled or interrupted run is visible and can be continued
- Long runs: report progress and estimated remaining runs to the user between runs

### Step 4 — Write Provenance (`evidence_pack/runs.yaml`)

```yaml
- run_id: Exp-01
  scenario_id: <task from evaluation_plan>
  command: "<exact command line>"
  seed: 42
  dataset: <name>  split: <split>
  status: COMPLETED | FAILED
  started: <ISO8601>  duration_s: <float>
  outputs: results/Exp-01/
  commit_sha: <sha>
  env_ref: evidence_pack/env.yaml
```

### Step 5 — Handoff

```
✅ exp-runner complete.
  - evidence_pack/runs.yaml   (N runs, M failed)
  - evidence_pack/env.yaml
  - results/<exp_id>/         (raw outputs per run)

Next step → /eval-runner with rd/evaluation_plan.md + evidence_pack/runs.yaml
(FAILED runs are excluded from metric aggregation — rerun or investigate first.)
```

---

## Rules

1. No run without a plan — unplanned exploration is allowed but belongs outside evidence (`eval-runner` UNPLANNED mode).
2. Seeds, dataset, split, and command line are recorded **verbatim** for every run; a run missing any of these is invalid and must be re-executed.
3. Compared experiments must share dataset/split/seed sets — if the plan violates this, stop and flag to the user.
4. Never overwrite a previous `run_id`; append new runs (`Exp-01b` for reruns) so regressions stay traceable.
5. Failures are evidence too: keep FAILED entries in runs.yaml.
6. A preregistered run starts only when `prereg.py check --before-run` passes; a completed run is not run again.

---

## Bundled Resources

| Resource | When to use |
|---|---|
| `scripts/prereg.py` | draft, fix and check a preregistration (`tests/`: `python -B -m unittest discover -s tests`) |
| `references/reference.md` | runs.yaml/env.yaml full schema, run matrix patterns, seed policy |
| `references/README_kr.md` | 한국어 사용 가이드 |
