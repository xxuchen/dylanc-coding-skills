# Quality gates

Strict defaults (apply stronger project/constitution requirements where present):

| Gate | Threshold |
| --- | --- |
| Approved atomic requirements/acceptance criteria | 100% mapped to passing executable cases |
| Required scenarios and identified regressions | 100% mapped to passing executable cases |
| Mandatory jobs | 100% executed and passed; zero skipped, zero empty JUnit suites |
| Changed business-code line coverage | >= 90% where applicable |
| Changed business-code branch coverage | >= 85% where applicable |
| Core domain mutation score | >= 80% where applicable |
| Blocking defects | 0 |
| Unresolved high/critical security defects | 0 |
| Independent design and review | Evidence present and accepted |

The project can configure thresholds before freeze according to approved quality policy; any deviation from these defaults requires recorded approval. Do not change applicability or thresholds after seeing results. Missing baselines or unknown denominators are BLOCKED, not 100%. Security, performance, architecture and concurrency checks are mandatory when the risk/project policy requires them. A pure documentation change may omit runtime/coverage checks only with explicit rationale; it still needs executable appropriate acceptance checks for strict PASS.

Environment readiness: a shared non-production development database, schema, services or configuration is valid by default. The environment_safe review check concerns actual non-production targets, protection of existing data, and prevention of real external effects; it does not require physical/logical isolation or a separate isolation approval unless explicitly mandated by project policy. See environment-policy.md. Initialization does not enforce feature acceptance thresholds.

Browser gate (Web projects): mandatory current, smoke and exploratory browser cases; related regression cases for identified UI-impact regressions. Every scenario and regression is mapped to a browser testcase or explicitly classified non-browser with independent review rationale. Each browser case requires fresh native JUnit, a unique captured Playwright trace ZIP and PNG screenshot, verified navigation, interaction, native browser assertion and planned HTTP responses. Missing evidence => BLOCKED; actual mandatory test failure => FAIL. See browser-first.md.

Pre-execution design gate (v0.4.0): candidate inventory, reasoned dispositions, independent approved plan, explicit case/obligation coverage and source references are mandatory. All four design files are hashed at freeze. The runner rejects missing or inconsistent mapping, unresolved candidates, unapproved review, or post-freeze modification. This is structural validation; independent semantic judgment is still required. See test-design.md.

## Mechanical checks

The Python runner freezes a JSON plan plus a SHA-256 fingerprint of tracked and non-ignored untracked project files (excluding verification runs). It runs predeclared argv, records exit codes, fresh logs and native JUnit XML; gate rechecks evidence digests and plan/source fingerprint. Test case keys are classname::name (empty classname allowed only if unambiguous). Every mapped ID must refer to a uniquely reported passing case in a JUnit job. A JUnit test with failure/error/skipped is not a passing case. An exit-only job never provides case coverage.

Every plan has requirements, scenarios and regressions maps of IDs to job/testcase pairs (one or more per ID; all must pass). Each requirement/scenario/regression ID must be traced to an approved source in the written matrix. Empty regressions require a reason; unknown regression scope is a review blocker. Job and run IDs use ASCII letters/digits/dot/hyphen/underscore, excluding . and ... Each mandatory job has unique output. No result from a different run is reused.

Metrics: metrics.json in the run directory is an object keyed by the plan's metric names. Each entry has integer numerator/denominator, and evidence (relative path to a raw tool report inside the run). The gate computes percentage and compares to the frozen plan minimum. The reviewer must verify raw reports, numerator/denominator and calculation scope. Declare raw metric reports in the producing job's artifacts array (unique files directly under the run directory). The runner rejects stale outputs, hashes them and requires the metric evidence to match an artifact captured by a passing job. Raw metrics must come from actual executed jobs; manual claims or whole-project coverage presented as changed-code coverage are forbidden. A missing or zero denominator is BLOCKED. See examples in assets.

Review: review.json must contain independent_design, independent_review, scope_complete, assertions_valid, environment_safe, applicability_valid, metrics_valid, source_approved (each true with corresponding evidence in design/review notes), blocking_defects and high_security_defects (nonnegative counts), and design_evidence/review_evidence paths. Any false/missing review check blocks strict acceptance. Confirmed defects fail. Review and metric input hashes are recorded in gate output for traceability.

## Limits

The script is a fail-closed evidence checker, not a trusted attestation system or security sandbox. It cannot infer missing requirements, validate the business semantics of an assertion, prove the independence of a reviewer, prove a command did not fabricate XML, inspect ignored environment/config contents, or guarantee all possible impacts. The agent/reviewer must inspect real evidence, independently check these matters, and follow project release rules. No claim of 100% software correctness.

Git finish bridge (v0.4.2-dev): an optional content identity independent of HEAD/staging is recorded separately from the strict snapshot, with path, file type/mode and actual content. All jobs and the gate must preserve it for reuse. `reuse-check` requires a clean committed worktree and re-evaluates the original PASS against its plan, design and artifact digests; it never writes a new gate or relaxes the existing freeze/run/gate rules. It returns REUSE_CANDIDATE only. Ignored configuration, runtime state, dependencies, freshness and scope remain consumer checks. Legacy evidence, unsupported index states and source/evidence drift cannot be reused via the bridge.

## Stage 4.1: pre-freeze policy binding

Canonical metric names: changed_line (90), changed_branch (85), core_mutation (80). For managed plans (knowledge_binding or runtime_binding), each canonical metric must appear at its applicable minimum or have exact reviewed omission rationale. Lowering any named canonical floor, including in legacy plans, requires explicit approval. If exceptions/omissions exist, plan.quality_policy={review,sha256} references a direct run-local approved review JSON: schema_version=1, decision, reviewer, provenance, target, baseline, exceptions (metric -> {default,minimum} exactly matching lowered values), omissions (managed omitted canonical metric -> nonempty rationale; empty/absent for legacy), evidence, evidence_sha256, reason. Actual approval evidence is a separate nonempty local file. No generated approvals. Plan and policy hashes are frozen; drift blocks execution and gate. Retain stronger approved project standards, valid actual denominators and original risk review. This protects named floors and omissions structurally; real metric applicability, authority, numerator/denominator and independent approval remain semantic review responsibilities. Only pre-existing frozen legacy plans retain original applicability semantics for the read-only `reuse-check` path. They cannot be newly frozen, run or gated under the old unmetered contract. A new unbound run must declare core_workflow=true. Synthetic fixture approvals are used only for mechanism tests.

## Managed same-content commit reuse

External reuse-check may accept a descendant commit with identical reviewed content and unchanged fixed comparison baseline only when actual mandatory scope, obligations, asset mapping, Git change paths and all nontransient scope facts match the original reviewed facts. Only HEAD/index transition and Git change layer bookkeeping may differ; new uncertainty blocks. Bound ignored inputs and original evidence still checked; no diagnostic reuse. This exception is confined to read-only REUSE_CANDIDATE, never freeze/run/gate or current PASS. Consumer still confirms environment and current required scope.

## Core workflow

Every new lightweight run without an existing managed knowledge/runtime binding must declare `core_workflow: true`. The runner rejects a new unmanaged plan that omits the marker, so omitting the marker cannot select the legacy unmetered path. The marker requires all three canonical metrics (changed-line 90%, changed-branch 85%, core mutation 80%) or an exact, pre-freeze approved omission/exception policy. The plan template includes the marker.

Only a run that was already frozen by an older version, whose original plan hash still matches and whose freeze record predates the workflow-mode marker, retains read-only legacy compatibility. It cannot be used to start a new unmetered run. New freezes record `workflow_mode` as `core` or `managed`.

Web plans in this workflow require real browser cases/traces and applicable API/DB evidence. Runtime identity binding is required only for existing managed service scope or explicit project policy. This marker does not introduce a new approval file or bypass any original gate. Explicit stricter project policies remain effective.
