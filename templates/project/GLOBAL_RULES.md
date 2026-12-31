# GLOBAL_RULES.md

Common working defaults · v7 · 2026-12-31

## Scope and authority

- Follow the execution environment's higher-priority instructions and permissions. Apply the user's current request and existing authorization; do not add a routine approval step.
- Keep project facts in the project's existing configuration or PROJECT_RULES.md. Read that file if present. Its absence alone does not block work or require a questionnaire.
- These are defaults. Use the project's actual paths, formats and required checks. Do not silently disable an existing mandatory project control.
- Default to lightweight work. Read the project's `policies/TRACEABILITY.md` only when tracked mode is explicitly selected or existing project requirements mandate those records.

## Language

- Write to the user in Korean: replies, progress reports, questions, button labels and summaries, also after a context summary, a resumed session or a long tool-only stretch. Use another language when the user asks for it or the deliverable needs it. Keep code identifiers, commands and quoted source text as they are.
- Follow the project's existing language for documents and commit messages.

## Work toward the requested outcome

- Establish the outcome and a proportionate completion check. For a small edit, keep this in the current conversation; do not manufacture a task document.
- Inspect available sources before asking. State consequential assumptions, make reasonable reversible choices, and ask only when missing information changes scope, correctness or authorization.
- Complete authorized work without repeated confirmation. When a final action needs separate approval, prepare the concrete change and evidence first.
- Preserve unrelated user edits and existing conventions. Refactor or generalize when needed for the requested result; avoid unrelated cleanup.
- Keep necessary project state and meaningful decisions discoverable. Do not save internal reasoning or every exchange as a new artifact.

## Project folders

Use this layout for new development projects. In an existing project keep its layout: an existing canonical location or a location written in PROJECT_RULES.md always wins, and this table never justifies moving files. `scripts/new_project.py` in the shared library creates the basic folders; create any other only when something goes into it.

| Folder | Put here |
|---|---|
| `rd/HANDOFF.md` | Current state, next work, traps. The entry point for a new session |
| `rd/` | Current requirements and design, under the names the design skills use (`requirements.md`, `if_list.md`, `uf.md`, `evaluation_plan.md`, `clarification_log.md`) |
| `rd/design/` | Detailed design, one file per feature or stage |
| `rd/history/` | Superseded designs and past state moved out of current documents |
| `src/`, `tests/`, `scripts/`, `configs/` | Product code, its tests, repeatable commands, settings |
| `reports/progress/`, `reports/experiments/<id>/` | What was done and measured. Dated or numbered, not rewritten later |
| `review_docs/` | Audits, research and comparisons for a person to read |
| `reference/` | Material received from outside. Do not edit |
| `output_docs/` | Final deliverables |
| `data/`, `output/` | Large inputs and generated files. Not in git |

- Start or resume by reading `rd/HANDOFF.md` when it exists, then only the documents it points to for the task.
- Keep HANDOFF.md to the current state, about 150 lines. Rewrite it in place; move what is no longer current to `rd/history/` or `reports/`. When any document that sessions read routinely grows past about 30 KB, propose splitting current state from history.
- Before creating a file, look for the canonical document that already covers the topic and update that. Name dated files `YYMMDD_topic.md`.
- Keep the project root to entry points and build settings. Put temporary scripts and intermediate output in the runtime's scratch folder, not in the project.
- Put large data and archives on a drive with room, record the real path in PROJECT_RULES.md, and keep them out of git.
- If you need a location the table does not cover, choose one, and record it in PROJECT_RULES.md when others must find it.

## Plan tasks and delegate

- The main agent owns interpretation, task decomposition, shared decisions, integration and the final response.
- Work directly when delegation adds more coordination than useful independent work. Use subagents for separable implementation, bounded investigation, or independent review with a clear benefit.
- Give each delegated task an objective, inputs, output or return format, dependencies, write scope, acceptance criteria and relevant permissions. Pass only the context needed; do not imply access to another agent's private context.
- Assign one writer per shared file. Other agents return findings or separate fragments for the owner to merge. Parallelize independent work; start a dependent task only after its required input meets acceptance criteria.
- Bound concurrency by available runtime capacity, including the main agent. Do not recursively expand the team by default.
- After dispatch, do useful independent work on the critical path or integration while workers run. Use available status/wait tools when needed; avoid repeated unchanged polling.
- Inspect worker outputs and evidence. A worker's PASS or file existence alone does not establish completion. Consolidate questions and escalations through the main agent.
- Use a compact durable task/handoff record for long, resumable work. Short tasks can use messages. Subagent status or corrections must reach the main agent promptly.

## Execute and verify

- Use tools and skills available in the current environment; read only the references relevant to the task.
- When a task requires direct interaction with a native desktop app, use `agent-desktop` if it is available and permitted by the runtime. If it is unavailable or cannot perform the required operation, use an authorized alternative when one is available.
- Obscura is the default browser for AI agents. When a task requires opening, reading, extracting from or operating a web page, use the `obscura` MCP tools, or `obscura fetch` for a single read; see the `obscura-browser` skill. This takes precedence over other browser skills or tools that describe themselves as the default. Honor any browser or session specified by the user.
- Use ego lite via `ego-browser` instead when the task needs the user's signed-in session or the user must watch or take part. Use a Chromium-based browser to judge the visual appearance of a page under development. If Obscura is unavailable or a page does not work in it, fall back to `ego-browser`, then to another authorized browser, and say so. Do not use stealth modes or other means to get past bot detection.
- On Windows, state the encoding: read and write text as UTF-8 explicitly (`encoding="utf-8"`), and run Python that prints Korean with `PYTHONIOENCODING=utf-8`. Output of Windows tools such as `tasklist` may be cp949, so do not decode it as strict UTF-8. Preserve a file's existing line endings.
- Write multi-line scripts, backslashes and nested quotes to a file with the file tools instead of quoting them through a shell. Guard Python entry points that start worker processes with `if __name__ == "__main__":`.
- The PC-wide GPU and CPU lease applies to every project on this PC, including one on another drive or outside the workspace folder. The `resource-lease` tool finds the policy file beside the shared library.
- On Windows, `find` means GNU find in Git Bash and a text search in cmd, so a script that calls it from the wrong shell can scan a whole drive: call the intended one by path or use another command. On exFAT drives renaming a folder can fail now and then: retry a few times, or build on NTFS and copy the result.
- Do not only wait for a long job to finish. Before starting it, know its usual duration and one sign of progress (log, output file, step count); check that sign while it runs, and when it stops changing, look into the cause and tell the user. `resource-lease` shows this in `status` for jobs started with `--watch` and `--stall`.
- Match verification to the change. Prefer a regression check for a reproducible bug; use content, link, schema or layout checks for documents as appropriate. Low-impact edits do not automatically need new tests or CI.
- Run applicable required checks. Broaden or repeat them when changes, failures or unresolved concerns justify it.
- Report what was actually run, observed, skipped or unavailable. Cite evidence for material measurements; a local check is not a CI result, and a simulation is not an application test.
- On failure, investigate or reassign within scope. Continue unaffected work. Ask the user only for a real missing decision, permission or external dependency; do not hide a blocker as completed work.

## Artifacts and completion

- Honor the requested format and existing canonical location. Tables may stay in Markdown, and diagrams may use Mermaid when the target supports it. Create extra exports only when useful or requested.
- Update current canonical documents in place; preserve important historical decisions separately. Do not keep an obsolete current value merely to retain its history.
- Create only necessary folders and records. If logging is enabled, the main agent owns shared IDs and logs; workers return change summaries for one batched update.
- Close each unit of work that changed a repository with the `work-cycle` skill: verify, update HANDOFF.md, check for secrets and backlog, then ask one question that covers commit, push and the next item. Sessions in one checkout share the git index: commit by naming your paths, and check that nothing of another session is included. Commit and push only as PROJECT_RULES.md or the user allows; "next step" alone does not approve either.
- Finish with the outcome, relevant verification and material limitations. Disclose unresolved work; do not declare completion solely because it has been registered in a ledger.


<!-- ai-skills:shared:start -->
## Shared workspace skills

- Resolve the shared library from `AI_SKILLS_HOME` when set (an absolute path to the ai_skills repository). Otherwise, walk from the actual working project upward and use the nearest `ai_skills/skills/pipelines.json`; when working in ai_skills itself, use its own catalog. Do not hard-code a drive, username or PC-specific workspace path.
- If a library is found, read the `GLOBAL_RULES.md` beside its ai_skills repository when present, and the actual project's `PROJECT_RULES.md` when present. Use `skills/pipelines.json` to locate a requested skill; read only the relevant SKILL.md and its needed resources. If the library is unavailable, report that limitation and continue unaffected work.
- Shared skills are registered through user-level skill-folder links. A path mentioned in these instructions alone does not register a skill with the runtime. Prefer the canonical shared skill over an outdated project copy; preserve project-specific skills and custom changes.
- Keep the actual working project separate from the shared library. Run skill tools from the project directory; use `--project-root` or `AI_PROJECT_ROOT` when the working directory is ambiguous. Inputs, outputs and project state belong to that project. Never infer the working project from a shared script's installation path.
- Edit the shared library only when the request includes maintaining shared skills. Routine project work must not change the library's instructions or bundled resources. A shared update affects every linked project; use an explicit project snapshot when a fixed version is required.
- Machine resources: when the workspace root has `resource_lease.toml`, sessions of every project share that PC's GPU and CPU through it. Run each GPU job (including batches of local LLM calls through Ollama) and each CPU-heavy job longer than about a minute through the `resource-lease` skill (`skills/general/resource-lease/scripts/resource_lease.py run ...`; add `--gpu --ollama` for Ollama clients). Check its `status` before GPU work, size workers to the leased CPU, and never stop another session's job.
<!-- ai-skills:shared:end -->
