# Structured design and evidence output (v0.5.0 stage 1 candidate)

The existing plan, four frozen design files, independent reviews, verify.py gates and real test requirements remain authoritative. These helpers only project structured facts and reduce repeated writing. Manual creation of the legacy artifacts remains supported. No new dependencies.

## One structured design source

Use the existing test-matrix.json version 1 format. Optional documentation extension for the renderer:

- documentation.scope, test_data, impact, risks, applicability, tools, browser_mode: actual project-specific narrative (no secrets).
- documentation.candidate_assessments: one object for every candidate, id matching candidate ID, assessment (review dimensions and reasons), before_assertion, after_assertion. For absent assertions explain why; do not invent them.
- documentation.review_scope and review_findings: actual independent reviewer's findings, array of finding/evidence/resolution. The existing review fields retain actual provenance and decision; do not generate approval from the helper.

Before freeze, use the installed script with the current project root and exact fresh run ID:

    python <skill>/scripts/design_docs.py mappings --root . --run-id <id>
    python <skill>/scripts/design_docs.py preview --root . --run-id <id>
    python <skill>/scripts/design_docs.py materialize --root . --run-id <id>

mappings projects coverage into the three plan maps; merge into the actual reviewed execution plan before preview. preview shows the business plan and candidate disposition counts without asserting approval. The reviewer reads actual inputs and the preview, reviews each relevant obligation and writes actual independent findings into the matrix. materialize checks consistency, requires recorded approved review, generates the three Markdown files and runs existing structural validation. It refuses overwrite or frozen runs; the matrix stays unchanged. Display the preview before formal test execution. Use manual legacy artifacts if the extension is unavailable, but never skip review. Neither renderer nor gate can prove reviewer independence or business semantics.

## Compact result and local evidence

After final independent review run `python <skill>/scripts/report.py finish --root . --run-id <id>` once. This combines gate and render and retains the gate exit status (0 pass, 1 fail, 2 blocked). If gate.json already exists, use render or summary, never rerun a recorded gate. If rendering fails, inspect gate.json and the local log and preserve recorded failures.

The separate gate command remains available:

    python <skill>/scripts/report.py gate --root . --run-id <id>

The wrapper executes the installed, unchanged verify.py gate once, saves full stdout/stderr to gate-command.log, verifies the recorded gate and returns its exit code and bounded summary. It refuses an existing gate or attempted wrapper log; if the original gate cannot produce a record, it reports BLOCKED and leaves the log for diagnosis. No independent acceptance logic or overwrite. If the legacy gate already ran, use summary/render below instead.

After original gate execution:

    python <skill>/scripts/report.py render --root . --run-id <id>
    python <skill>/scripts/report.py summary --root . --run-id <id>
    python <skill>/scripts/report.py log-index --root . --run-id <id> --job <job>

render and summary re-evaluate the recorded gate without modifying evidence; stale/tampered gate, source or artifacts block. They return the original gate status/exit code. render writes report.generated.md once, never overwriting a report. It includes all mapped cases, complete failures/blockers, sources, jobs and evidence references. summary limits lists (40 items), records omitted counts and links to full local evidence. It does not return raw log text, commands or actual environment values. Identifiers/metadata still require sensitivity review. log-index scans a planned job log locally, records counts and byte offsets for common warning/error patterns, with no raw text in stdout; unrecognized errors can be present. It is diagnostic only, never an acceptance signal. Inspect full original evidence when needed, especially unknown or failing results. A nonzero gate result must never be hidden by summarization.

Complete the user-facing report using actual business findings, actual values/expected differences, runtime provenance, external boundaries, browser mode, semantic reviewer findings, risks and cleanup. Raw logs, traces, generated local reports can contain sensitive content; keep under ignored runs, redact separately before sharing and never change hashed originals. The generated report is a projection, not full independent semantic review or new acceptance.

If helper is unavailable or reports BLOCKED, preserve actual failure, investigate locally, use the legacy report flow where appropriate; do not claim a current PASS from stale evidence. Token savings need actual host measurements.

## Stage 4.1 design fragments and plan assembly

`design_docs.py reuse --root . --origin-run <prior-managed-run> --run-id <fresh-run>` reads the current explicit plan and prior captured passing managed design. It writes a new local design.reuse.json with reusable candidate fragments, prior provenance and remaining obligation cases; requires same worktree, matching asset/native identity, exact case obligations and source digests, and intact original artifacts. Unrelated file changes may preserve a candidate but never grant current approval. Inspect current authoritative rules, unknown impact and candidate inventory; independently review a new matrix and execute every current mandatory job. Never copy prior approval.

`design_docs.py assemble --root . --run-id <fresh-run>` derives requirements/scenarios/regressions from test-matrix.json and explicit plan.base.json fields, rejects conflicting mappings, and creates plan.json exclusively. Supply all existing applicable quality/runtime/scope inputs; complete actual scope/design approvals before freeze. No auto approval, no guessed native mapping, no replacement of existing files. Existing manual workflow remains valid.

## Thin execution entry (stage 4.1)

For an explicit acceptance run only, use `python <skill>/scripts/report.py prepare --root . --run-id <id>` after independently reviewed inputs are available. Assemble from plan.base.json and matrix only if plan.json absent; bind actual completed scope review only when its digest is missing; validate existing bindings; materialize the three documents only when all absent. Partial/mismatched documents or pending reviews block. Output READY_FOR_USER_PLAN_REVIEW is structural readiness only. Present the actual business plan to the user and resolve risks before execution. No installation or startup. Legacy manually prepared inputs are supported.

`python <skill>/scripts/report.py execute --root . --run-id <id>` invokes the original strict freeze and jobs, or original reviewed foreground runtime session with cleanup. Only a fresh run is accepted. An exclusive execution marker preserves attempted runs. Exit codes 0/1 from native execution are retained and do not themselves certify business success; continue remaining safely executable mandatory jobs, stop on blocked runner status, preserve logs. EXECUTED_REVIEW_REQUIRED is not PASS. Conduct the real separate final independent review, then use existing gate/render. Original individual commands remain valid. Never invent an approval or overwrite failure evidence.

## Pre-design reuse (stage 4.2)

Before constructing a new plan, for an exact active feature ID and a known prior managed run, use the same `design_docs.py reuse --root . --origin-run <prior> --run-id <fresh> --target <feature-id>`. No current plan is needed. This extracts unchanged source-bound historical fragments and marks assets without eligible history as gaps. Phase PRE_DESIGN, remaining obligations unknown until current authority/impact/design review; no new plan, approval or PASS. Use these leads directly during independent design, not as a substitute for finding current/new requirements. Later plan-based reuse remains available when needed; do not execute both by default (each writes a separate fresh-run reuse artifact). No requirement to invoke reuse when no useful history exists.
