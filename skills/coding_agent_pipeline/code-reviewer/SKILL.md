---
name: code-reviewer
description: 코드의 계약·논리·품질을 리뷰한다. "코드 리뷰해줘", "구현 검토해줘", "버그 찾아줘", "PR 리뷰", "코드 확인해줘", "개선점 찾아줘", "review this code" 요청이나 구현이 끝나 병합 전에 확인할 때 사용한다. 누가 구현했든 UF/IF 계약과 요구사항에 대조해 심각도별 지적을 review_report.md로 낸다. 체인 연결과 증거 검사는 uf-chain-validator가 한다.
---

Path examples below use the new-project convention. Honor user-specified and existing canonical locations first; search those before treating a shorthand input as missing. Do not move existing documents to satisfy these examples.

# Code-Reviewer

Reviews code against three lenses: contract compliance, logic correctness, and code quality.
Outputs a structured finding report that feeds directly into `cursor-task-formatter`.

> **경계**: 이 스킬은 누가 구현했든 코드의 계약·논리·품질을 본다. UF 체인의 연결, 검증 소유권, 증거가
> 갖춰졌는지는 `uf-chain-validator`가 본다. 관점이 다르므로(3-렌즈, 3-Gate) 한쪽 통과가 다른 쪽을 대신하지 않는다.

> **Read `references/review_criteria.md`** for the full checklist before reviewing.

---

## Bundled Resources

| File | When to use |
|---|---|
| `references/review_criteria.md` | Full checklist: contract, logic, quality criteria |
| `assets/review_report_template.md` | Template for the output report |

---

## Input

- **Code files** — the implementation to review (required; which agent wrote it is irrelevant)
- **UF specs / task docs** — `docs/ai/tasks/*.md` or `rd/uf.md` (check `rd/` first by the new-project design-folder convention, then project root; use as contract reference if available — if neither is found, say so explicitly in the report header: contract lenses were skipped)

**Output filename (fixed contract):** save the finding report as `review_report.md`
(project root or `reports/review/`) — `cursor-task-formatter` Mode B consumes exactly
this file.
- **requirements.md** — for acceptance criteria cross-check (optional)

If no spec is provided, review against general best practices and note that contract compliance
could not be checked.

---

## Review Lenses

### 1. Contract Compliance
Check each reviewed function against its UF spec:
- Does the signature match (param names, types, return type)?
- Are all documented edge cases handled?
- Do outputs match the specified shape/type?

### 2. Logic Correctness
- Off-by-one errors, null/undefined handling, type coercion issues
- Control flow completeness (are all branches handled?)
- Error propagation (are exceptions caught at the right level?)

### 3. Code Quality
- Readability: are variable/function names clear?
- Duplication: is any logic repeated that should be extracted?
- Single responsibility: does each function do exactly one thing?
- Test coverage: are edge cases from the spec covered by tests?

---

## Output Format

Use `assets/review_report_template.md`. Structure findings as:

```
[SEVERITY] FINDING-N: <one-line summary>
File: <path>, Line: <range>
Issue: <what's wrong>
Fix: <what correct code should do>
```

**Severity levels:**
- `[CRITICAL]` — contract violation, data corruption, security issue → must fix before merge
- `[WARN]` — logic gap, missing edge case, poor error handling → should fix
- `[SUGGEST]` — quality improvement, readability, test coverage → nice to have

---

## Execution

1. Read the code files
2. If spec files exist, read them and list the contracts being checked
3. Apply all three review lenses, file by file
4. Write the report using the template
5. At the end, print a **Review Summary** line:
   `Summary: N critical, N warnings, N suggestions — [PASS/NEEDS WORK]`
6. If findings exist, name the next step: code written in this pipeline goes back to `uf-implementor` (or `if-integrator`
   for integration code); for code written by an external coding agent, run `cursor-task-formatter` on this report.

---

## Rules

- Be specific: cite file, line number, and exact variable/function names.
- Be constructive: every finding must include a "Fix:" that states the correct behavior.
- Don't invent requirements — if a behavior isn't specified, mark it `[SUGGEST]` not `[CRITICAL]`.
- Focus on the diff: if reviewing a PR, only comment on changed lines unless they break existing contracts.
