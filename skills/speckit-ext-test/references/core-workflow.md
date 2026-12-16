# Core workflow: lightweight knowledge and native verification

Default for new projects without an existing managed catalog. The index is optional, derived and reviewable in normal Git. It never defines approval, effective business obligations or acceptance. Spec Kit and approved project decisions remain the source of business expectations.

## 1. Reuse only useful knowledge

Use one small optional file, .specify/verification/feature-index.json, version 1. Each feature has stable id, name, sources (project-relative nonsecret file -> actual SHA-256), tests (native test paths also present in sources), depends_on (known feature IDs this feature consumes), optional notes (short operation/source locator summary), optional unknowns (actual unresolved limitations). No copied complete specifications, requirement lifecycle, evidence logs, PASS/FRESH state or secrets. See assets/feature-index.example.json for shape only.

At init, after tool readiness, capture a few useful actual features; no all-project mapping. Inspect approved Spec and actual operation paths. On normal acceptance use:

    python <skill>/scripts/feature_index.py query --root . --target <id-or-exact-name> --base <confirmed-ref>
    python <skill>/scripts/feature_index.py fingerprints --root . --path specs/actual/spec.md --path src/actual.py --path tests/test_actual.py

For `all`, bare `maintain` / `maintain all`, query target `all`; for `maintain <feature-id>`, query that exact ID. New lightweight maintenance is the same current acceptance flow with broader or selected scope, using native tests and current evidence. Do not call `scripts/maintain.py` or load `references/maintenance.md` here: those implement the legacy managed-catalog maintenance contract. The helper uses actual Git committed/staged/worktree/untracked changes (confirmed base) and actual bytes of relevant indexed source/test files, never timestamps alone. It identifies mapped changes, downstream consumers and prerequisite context separately. Changing a consumer does not automatically require every sibling sharing a dependency; changing the dependency itself can affect its known consumers. SOURCE_MATCH is a reading lead only. A matching mapped path does not prove unchanged dynamic behavior or complete knowledge. Follow the actual call/data/control path, inspect new or unmapped files, changed shared configuration/contracts, unknown dependencies and real behavior. For important unclassified impact expand scope or BLOCKED. Missing target, missing index, unreadable sources or uncertain base require actual source analysis. No automatic exclusion from testing.

Outputs are advisory, bounded record/unmapped path pages (limit/offset); expand only relevant pages and inspect targeted single-file diffs rather than dumping unbounded `git diff --stat`, `git ls-tree -r`, or full build logs to stdout. The query reports cyclic dependency groups in `dependency_cycles` and adds a review reason; resolve the actual feature boundary before relying on that relationship. The index never repairs or removes dependency edges automatically. A source drift can add a consumer to uninspected_candidates; inspect its real sources. Never treat omitted records as tested.

## 1.5 Deterministic evidence helpers (avoid ad-hoc wrapper scripts)

Use the bundled standard-library helper instead of rewriting XML/coverage scripts per run:

    python <skill>/scripts/evidence_metrics.py merge-junit --input-glob "<surefire>/TEST-*.xml" --output <run>/backend.xml
    python <skill>/scripts/evidence_metrics.py merge-junit --jest-json <run>/jest.json --output <run>/frontend.xml
    python <skill>/scripts/evidence_metrics.py changed-coverage --root . --base <confirmed-ref> --jacoco <run>/jacoco-raw.xml --pit <run>/pit-mutations.xml --write-metrics <run>/metrics.json

`changed-coverage` includes non-ignored untracked sources alongside staged and committed additions. All executable lines reported for a new source count. Use the same reviewed `--path-prefix` scope for Git changes and instrumentation. Missing line data for a recognized new business source stops metric generation (exit 2). Keep acceptance BLOCKED until the report and scope agree. Preserve the original run when correcting instrumentation.

`merge-junit` carries forward JUnit summary errors and Jest suite or run failures, even when no assertion ran in the failed suite. Keep the native runner exit code and raw reports. A successful conversion only confirms that the XML was written. The gate checks that XML and the job exit code independently.

## 2. Update without a second framework

Before freeze, update only affected index records using fingerprints from actual source/test files after inspecting changes; add new relevant features as encountered. Keep notes brief and point to actual Spec, code, interface, data and tests. If a record is uncertain, record unknowns or omit it rather than inventing a mapping. Review the Git diff, do not overwrite existing user edits or unrelated data. No automated migration, special publication review, multi-file transaction or independent trust-state service is needed. Record actual outcomes in existing run reports; preserve previous failures. If tracked index changes after freeze, a new run is required. The index is not a verification result and may be omitted entirely; its absence never waives test design/scope review.

Synchronize actual project-native tests using normal file edits plus reviewed Git diff. Protect approved expected values and existing coverage. A UI locator/technical contract change can adjust the driver; a changed business assertion requires an approved rule change or independently established correction. Preserve relevant previous regressions and review any deletion, skip or weakened assertion; use negative controls when applicable. Do not overwrite conflicting uncommitted user files. If unsafe, report the conflict and stop the affected update. Reuse project-native fixtures, startup and cleanup. No automatic business code or official Spec changes.

## 3. Same strict evidence, fewer orchestration steps

Use existing plan and matrix with core_workflow=true. Canonical quality floors/approved applicability remain mandatory (quality-gates.md). Independent pre-execution review covers approved expectations, impact/cases, actual test diff, safe runtime/side effects and metric applicability in one session. The existing structured output helper derives legacy documents and mappings from the reviewed matrix. For ordinary new projects, use project-native startup/test commands and capture actual endpoint, API, applicable DB/schema and side-effect evidence in native test artifacts. Runtime identity binding is required only for an existing managed service scope or explicit project policy. If such a policy applies, prepare its evidence during the same review session; do not create identity adapters or extra review files for ordinary new projects. Pure in-process cases use the usual original runner. Web always uses actual browser and applicable API/DB evidence. Independent post-execution review checks raw results and all applicable gates. The final reviewer must differ from the test designer, identify the actual review context/session and produce new evidence after execution; the evidence cannot reuse the four frozen design artifacts. A declared identity or provenance string cannot authenticate a real separate session. If a separate review context is unavailable, strict acceptance remains BLOCKED. Two review sessions, not two approvals substituted for multiple distinct obligations.

Use the current report.py prepare/execute/gate and existing final report/runner. Current feature, relevant regression, core smoke, exploration, native case mappings, coverage and actual execution stay mandatory. Failure must be preserved. No new tool installation during ordinary acceptance. No cached PASS.

## 4. Existing candidate installations

Old managed catalogs, pending journals, strict policies and frozen reports retain original semantics. The new index does not override them. Existing legacy catalog readers are compatibility/exceptional paths; do not automatically create, remove, replace or migrate such catalogs. Their original binding controls remain effective. Explicitly requested future migration requires actual project evidence and review; do not bypass an existing gate. Enhanced runtime instrumentation, special transactions and statistical/ablation work are outside the default user workflow. Real measurement is still required before formal release.
