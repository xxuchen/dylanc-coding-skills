# Legacy managed-catalog maintenance and evidence-backed project knowledge

**Legacy managed-catalog path only.** Use this reference only when the project already has `.specify/verification/knowledge/catalog.json`, a pending managed transaction, or an explicit strict managed-runtime policy. New lightweight projects use [core-workflow.md](core-workflow.md) and the feature index; do not create a managed catalog merely to run `maintain`.

User entry in legacy managed mode: maintain (all known active features), maintain all, maintain <exact-feature-id>. Resolve other names/aliases through actual catalog query; spec=maintain escapes a same-named feature. No background automation. Follow original safe tool preflight, environment, Spec authority, independent design/review and actual browser/API/DB acceptance. If the catalog is missing or invalid, stop this legacy workflow and report BLOCKED; do not create a catalog merely to run maintenance. New lightweight projects must use core-workflow.md.

## 1. Inspect and reconcile

Create fresh run directory. For all or explicit feature ID:

    python <skill>/scripts/maintain.py inventory --root . --run-id <id> --target all

Writes maintenance.inventory.json with actual catalog and workspace identity, known active feature IDs, stable content-derived IDs for each indexed entrypoint, precondition, operation, interface, data and side-effect check, related historical defects, source states, candidate gaps and unknowns. Output summary is bounded; inspect full local inventory and any omitted audit pages. Audit is heuristic; discover actual dynamic/unmapped entries and reconcile. Review stale knowledge, real source, actual operation, test paths and business expectation; use existing guarded assets/reconciliation to propose/publish changed records before freeze. No product code or approved Spec writes. Repeat discovery in a fresh run when scope changes. Record all affected scope, even beyond originally selected feature.

## 2. Plan actual operation tests

Use the original strict plan and scope contract. Add plan.maintenance={schema_version:1,mode:all/scoped,feature_ids:[...],checks:{<check-id>:{job,case,artifact}}}. Obtain exact current check IDs from inventory or actual current catalog; all mode requires every active registered feature; additional discovered entries must be included and independently reviewed. Checks cover all mapped operation/entrypoint/data/etc metadata; map every check to a real planned native case and captured raw artifact. Artifact may support multiple checks if independent reviewer verifies actual per-check evidence. Page entrypoints need mapped real browser cases; other applicable Web, API, database, security and runtime assertions remain under original gates. A requirement-free legacy feature remains unverified unless proper authority and evidence are established. Bind actual scope with scope_contract, and reviewed runtime_binding via runtime-controls. Runtime contract is mandatory for maintenance proof. Do not add hardcoded identity endpoints. If adapter unsupported, report BLOCKED or safe diagnostics, never claim identity.

Freeze binds maintenance checks and catalog. Run real native tests and actual services; use original runtime/quality gates. Missing actual check artifacts/native cases block PASS; actual product test failures remain FAIL. Gate does not by itself prove every operation's semantics; independent operation review follows.

## 3. Record the actual evidence and issue dispositions

After original gate.json (PASS/FAIL/BLOCKED), create maintenance.review.json with schema_version=1, gate_sha256, plan_sha256, reviewer, provenance, evidence (separate local review file), evidence_sha256, checks (every check ID -> {decision:VERIFIED/FAILED/UNVERIFIED,reason}), issues (list), unknowns_resolved (boolean). Review genuine actual operation evidence; never fill approvals based on code observations or automatically. Review any environmental, test or knowledge mismatch. Issue rows: id, classification (KNOWLEDGE_STALE/TEST_DEFECT/PRODUCT_DEFECT/ENVIRONMENT/FLAKY/UNKNOWN), feature_ids, asset_ids, job, case, evidence, evidence_sha256, reason. PRODUCT_DEFECT requires a real failing native testcase, original FAIL verdict and mapped active regression asset; independent reviewer distinguishes actual product issue from test defect. Other classifications remain reviewed diagnoses, not mechanically inferred root causes. Preserve original failures; do not retry until green or change product.

    python <skill>/scripts/maintain.py record --root . --run-id <id>

Re-evaluates the original gate from frozen actual inputs and raw reports, checks per-operation result/artifact and review, writes exclusive maintenance.result.json. VERIFIED_IN_RUN and VALID_IN_RUN require actual passing native, original gate and runtime proof with independent operation review; feature with unknowns or unresolved review remains UNVERIFIED. VERIFIED_SCOPE refers to reviewed indexed scope of this run only, not all undiscovered project features. PRODUCT_FAILURE and INCOMPLETE remain separate. Record refuses changed inputs/evidence; preserve failed evidence and perform new run for corrections. No current PASS is minted by maintenance.

## 4. History and defect regressions

    python <skill>/scripts/maintain.py history --root . --target <feature-id-or-asset-id-or-issue-id> --limit 10

Local immutable run results; checks proof hashes. Matching snapshot can be recalculated for historical consistency; changed source or catalog -> STALE; history always runtime_status=NOT_RUN and no new acceptance. Use prior reviewed issue evidence as regression candidate. No automatic promotion of arbitrary log strings to known defect. To persist a reviewed historical defect in the shared catalog, optional known_defects records {id,feature_ids,asset_ids,source_refs,review_ref} refer to actual historical authority (history/spec/contract) and actual reviewed active regression assets. Use safe reviewed publication; do not store raw private logs in shared catalog. IDs, original authority fragment and previous feature scope cannot silently disappear; retired feature history must retain active replacement coverage. Scope contract expands affected features via these defect associations and requires defect:<id> regression mapping to every required native asset. Stale defect mappings block applicable scope until reviewed correction. Human/Agent decides equivalence and actual diagnosis; no unattended product fix. Unknown historical authority cannot become an approved business rule.

## Limits

This is an initial maintenance loop: explicit mode, audited inventory, native/evidence bound operation checks, local historical states and shared reviewed defect mapping. No assertion-semantic proof for arbitrary frameworks, authenticated reviewer identity, complete dynamic discovery, full FRESH/VALID cache certification, large catalog migration, automatic history-to-catalog approval, generic data cleanup or production/remote runtime support. Correct/reflect lessons should be encoded as actual regression tests/rules after independent review. Keep older tool setup, native suites and strict quality gates. Actual Coding Agent behavior and cost remain to be evaluated.

## Stage 4.1 exact-snapshot knowledge projection

Use `maintain.py trust --root . --run-id <maintenance-run> --target <exact-feature-id-or-asset-id-or-all>`. Bounded read-only results; explicit origin only. Recalculate recorded maintenance, original strict gate, actual sources, review and all bound evidence. FRESH/VALID mean evidence supports knowledge/asset on the exact bound source/config snapshot, not a current execution or proof of live environment. Changed snapshot/catalog -> STALE; corrupt, unresolved, unavailable or unverified evidence -> UNVERIFIED. Retired records excluded. Even unrelated source changes remain conservative STALE until reviewed impact can establish a valid cross-snapshot proof. Never persist these as new approval or skip current execution.
