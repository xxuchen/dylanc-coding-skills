# Verification workflow

## 1. Resolve scope and baseline

- Inspect AGENTS.md, .specify/memory/constitution.md, project configuration and actual Spec Kit integration. Typical feature artifacts: specs/<feature>/spec.md, plan.md, tasks.md, contracts/, data-model.md, quickstart.md; actual project paths override these conventions.
- Bug mode: locate .specify/bugs/<slug>/assessment.md, fix.md, test.md if present, and original effective feature specification. Never overwrite official bug test.md. A past verified status or checked task is not evidence for this run.
- For historical functionality resolve later amendments and conflicts using approved artifacts; a contradictory or incomplete requirement blocks full acceptance.
- Identify precise acceptance criteria, rules and requirement IDs. If missing IDs assign stable local trace IDs with file/section/line references without editing the spec. Record approval source; do not assume approval from a file's existence.
- Inspect Git HEAD, staged/unstaged/untracked changes, relevant feature commits and confirmed baseline. Use git diff with the correct comparison range (merge-base only when appropriate), dependency/call graph, routes, schemas, migrations, shared components, permissions, events and upstream/downstream integrations. For historic/full mode use current inventory and relevant release history; do not invent a diff.
- Classify risks and define regression inventory. When no change baseline is known, explicitly broaden the suite; if coverage cannot be justified, block.

## 2. Independent design and preparation

- Use a fresh agent/context to read the approved requirements, design expected values and negative/edge cases without taking assertions from the implementation. Then reconcile against impact analysis. Record agent/session provenance and review artifacts, not hidden reasoning.
- Use a separate review context after execution. If delegation is unavailable, proceed with useful tests but record BLOCKED for strict acceptance.
- Map each atomic acceptance condition, required scenario and regression ID to concrete automated testcase identifiers. Use separate assertions for UI display, actual API contract, persisted data and side effects. For bugs verify original reproduction steps; prefer red-before/green-after on a safe pre-fix snapshot. Never reset the user's worktree; if pre-fix reproduction is unavailable document why and retain the regression.
- Select applicable checks from unit, integration, API, real browser E2E, SQL/DB, full/targeted regression, architecture, coverage, mutation, security and performance. Record reasons for inapplicable checks. Never label a missing tool inapplicable.
- Discover project-native commands and tools (JUnit/Spring Boot Test, REST Assured, Playwright, SQL, JaCoCo/diff coverage, PIT, ArchUnit, OWASP ZAP, k6/JMeter or equivalents). Use Playwright webServer or trusted project startup scripts if suitable. Reuse the project's existing development environment and database by default, including a shared dev/test database or schema; no isolation approval or duplicate database is required. Use a sandbox for external-provider actions that could cause real side effects. Validate actual endpoints, credentials scope, database identity and health before any write; use identifiable test records and preserve existing development data. See environment-policy.md. Reuse existing tooling. If missing, block and request explicit init; do not install during feature acceptance. Init may install only reviewed, compatible test-scoped dependencies within permitted project scope. No global installation or privilege escalation by default.
- Capture original Git status; avoid unrelated changes. Generate deterministic tests and uniquely identifiable, non-destructive fixtures in the existing development environment; use transactions or targeted cleanup when practical. Review existing test changes for deleted/relaxed assertions. Configure native JUnit XML with unique testcase classname/name pairs; multiple shards use separate planned jobs. For static checks use exit-only jobs with logs, never to satisfy functional traceability.

## Browser-first scope and exploration

Follow [browser-first.md](browser-first.md). Web projects must use the browser plan and fresh per-case evidence even when Spec has no UI test. Inspect real pages before freezing, inventory current/related/core journeys and exploratory findings, classify every scenario/regression as browser-covered or explicitly non-browser with reason. Preserve reusable regression tests in project test directories. Record the user's business-level steps and expected outcomes; derive expected values independently of actual behavior.

## Independent candidate review and test plan

Follow [test-design.md](test-design.md) for mandatory candidate inventory, dispositions, independent plan review and four frozen design artifacts. Show business plan to user before final execution; no silent exclusion of approved requirements. Resolve contradictory expected results against authoritative approved requirements; preserve original candidate/failed evidence.

## 3. Freeze and execute

- Use the project config generated and completed by explicit init; run static doctor preflight and required live probes after ordinary permitted development startup. Preserve existing config and approved quality thresholds. Readiness is separate from acceptance; freeze actual feature-specific test commands and evidence in the run plan. Exclude .specify/verification/runs/ from version control (local exclude or approved .gitignore entry); keep sanitized report only if requested.
- Create a fresh run directory, generate and independently review the four design artifacts, fill assets/plan.example.json as plan.json there with real source references, command argv, expected testcase keys, risks, baseline, environment, applicability and required metrics. All jobs in the plan are mandatory. JUnit report paths are relative to this run directory; configure each command to write a fresh XML there. Use explicit absolute paths or a project-relative report destination in argv. Use Python executable appropriate to the host (python/python3/py -3).
- Run bundled script using its actual installed absolute path:
  
      python <skill>/scripts/verify.py freeze --root . --run-id <id>
      python <skill>/scripts/verify.py run --root . --run-id <id> --job <job-id>
      python <skill>/scripts/verify.py gate --root . --run-id <id>

- Run every job, including after a failure if safe; no shell chaining. On Windows use actual executable or explicitly configured trusted shell wrapper where needed. The runner executes argv without shell=True. Native tests must provide correct process exit codes, JUnit reports and deterministic assertions. The runner stores output locally and checks snapshot/plan drift. Avoid secrets in stdout/stderr; redact sensitive artifacts before sharing, and never edit evidence after it is hashed. A timeout is a failure or incomplete run; inspect and stop only orphan processes owned by this run. The runner does not manage background servers or guarantee termination of descendant processes.
- Validate actual browser and API endpoints; screenshots, traces, API/SQL assertions and native reports complement each other. Record exact commands, versions, test data identifiers, timestamps and environment provenance. Do not use an old browser screenshot or previously generated XML as a result.
- Coverage/metric jobs must declare their fresh raw reports in the job's artifacts array and generate those files during execution. Prepare metrics.json from those reports as described in quality-gates.md. Distinguish changed-line/branch metrics from whole-repo coverage; use appropriate diff coverage or a reviewed adapter. If unable to measure an applicable metric, block.
- A separate post-execution reviewer writes review.json (sample in assets) with reviewer identity, actual session/context provenance and evidence paths. The final reviewer must differ from the test designer; final review evidence must be newly produced after execution and separate from all four frozen pre-execution design artifacts. Inspect real assertions, source links, raw reports, applicability, regression inventory, environment and cleanup; report adverse findings. The gate checks declared identity, resolved-path separation and hashes. It cannot prove the evidence creation time, actual reviewer identity or session isolation; if a separate review context is unavailable, keep strict acceptance BLOCKED.
- Run gate, inspect gate.json, render report.md. Preserve artifacts; clean only resources owned by the run. If rerunning after any plan/source change, create a new run ID, not a rewrite of previous evidence.

## 4. Result

Return concise Chinese unless requested otherwise: target, PASS/FAIL/BLOCKED, requirement/scenario/regression counts, failed and missing gates, defect evidence, report path, test assets, remaining risks. No automatic fix, merge or deployment. A release requires the project's separate CI/review/release process.
