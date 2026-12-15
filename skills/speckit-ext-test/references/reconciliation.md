# Incremental reconciliation and guarded test synchronization (stage 3.1 candidate)

**Stage 3.1 binding contract:** read [stage31.md](stage31.md) for required scope facts, reviewed actual test changes, per-assertion mapping, historic Git locators and batch recovery. Those additions supersede the earlier stage-3 schema where different.

Use only during explicit acceptance/init as permitted, never background work. Existing safety, browser, scope and independent-review requirements remain mandatory. Doctor remains read-only. No product/Spec edits, Git commit/merge, automatic approval or automatic test retry.

## 1. Capture and inspect changes

Create a fresh ignored run directory before touching tests. Capture the current working bytes and Git identity, including explicit nonsecret ignored inputs:

    python <skill>/scripts/reconcile.py capture --root . --run-id <baseline-id> --extra path/to/nonsecret-runtime-config.json
    python <skill>/scripts/reconcile.py diff --root . --base <confirmed-ref> --baseline-run <baseline-id> --limit 20

Use a separate real previous trusted baseline where available for product changes, and a current baseline before test edits. Baseline is a local manifest, not a PASS. Git changes retain committed/staged/worktree/untracked and both rename sides. The manifest hashes actual files rather than mtime, includes selected ignored inputs, and records HEAD/index/worktree identity. Compare only within the same actual worktree. Hidden flags, unknown base, non-ancestor history, unsupported/sensitive paths and missing inputs require expansion and review. No baseline means unknown; no change does not prove no impact. Never use secret values or low-entropy secret digests as shared metadata. Explicit nonsecret runtime inputs are only file identity; actual process/build/environment identity remains stage 4.

Impact output is paged; consult all relevant pages. It propagates across mapped requirements, assets, explicit dependencies and stale sources, conservatively both directions. Unmapped paths/shared config/unknown boundaries trigger all-known-feature fallback; run real core smoke/exploration and investigate new and dynamic entries. This is a candidate set, not an automatic exclusion list or proof of completeness. Review actual Git changes, source, runtime contracts and risk assumptions before accepting scope.

## 2. Guard a test-file update

Use the existing native tests; propose the entire new UTF-8 file as a local candidate in the current run. Keep old evidence. Capture baseline before editing, and use a clean tracked test or exclusive new file in an existing test directory. A file with user changes, unsafe path, missing indexed assertions or uncertain scope requires separate manual resolution; do not overwrite. The helper applies one file per explicit reviewed request, not an automatic multi-file transaction.

asset.request.json fields (schema_version=1): id (unique), path (recognized project native test file), action (driver_only / approved_change / correct_test / new_test), baseline_run, before_sha256 (null only for new), candidate (direct run filename), candidate_sha256, catalog_sha256, scope, obligations (explicit effective requirement IDs). For existing files, capture current HEAD and bytes before test edits. New tests also require actual approved obligations.

- driver_only: exact protected old assertion fragments must remain present and all old obligation IDs remain covered. Locator changes need actual operation review.
- approved_change: old rule IDs may be replaced only through an explicit approved same-rule supersedes chain and preserved other obligations. The catalog must already record the reviewed target requirement; no observed-code-based expected values.
- correct_test: preserve obligation IDs, independently confirm correct approved business expectation and record why prior assertion was wrong.
- new_test: exclusive creation, never overwrite an existing path.
- Candidate skip/only/disabled indicators block this automated helper; detection is heuristic and cannot prove arbitrary test semantics.

asset.review.json fields: schema_version=1, request_sha256, reviewer, provenance, decision=APPROVED, reason, evidence (separate direct run file), evidence_sha256, assertions_reviewed, coverage_reviewed, operation_reviewed (actual independent review, all true). Review exact candidate and request, source/expectation, coverage, operation meaning and user permission. Do not generate approval flags without genuine review.

    python <skill>/scripts/assets.py check --root . --run-id <id>
    python <skill>/scripts/assets.py apply --root . --run-id <id>

apply rechecks hashes and clean destination, locks cooperating writers, creates an asset-pending journal before publication and writes asset-change-<id>.json after successful write. Existing-file replacement is same-directory atomic; exclusive new creation uses a same-filesystem hard link and blocks if unsupported. No forced lock breaking, rollback of user changes or retry. Pending journal or stale lock requires inspecting actual bytes and ownership before a separate explicit recovery; preserve failures. A noncooperating editor or crash after publication can still require reconciliation. Batch synchronization is available through asset_batch.py; pending batches block acceptance. No OS-level multi-file atomic guarantee.

After apply, re-index actual new assertion/driver locators and native cases, verify coverage, and publish the reviewed catalog. For test deletion/retirement or unsupported languages/fixtures, do not use this automated helper; retain historical records and review equivalence or explicit retirement. Actual runtime/semantic validation remains mandatory; APPLIED_UNVERIFIED is not VALID.

## 3. Publish candidate catalog

Prepare catalog.candidate.json in the current unfrozen run. Resolve actual source bytes and reviewed records, including archival approved source if a Spec was edited in place. Preserve existing requirement/feature/asset IDs; approved old atomic source and approval fragments must remain identical (relocation permitted), new business revision uses a new ID and explicit relation. The helper rejects deletion of prior stable records; stage 3.1 supports explicit retirement and historical Git locators. Complete migration and semantic validation remain future work.

catalog.review.json: schema_version=1, old_sha256 (null when absent), candidate_sha256, reviewer, provenance, decision=APPROVED, evidence_path (separate actual project review source outside verification internals), evidence_sha256. Actual scope and semantics reviewed independently. Hashes and metadata cannot authenticate human approval.

    python <skill>/scripts/reconcile.py publish --root . --run-id <id> --expected <old-digest-or-ABSENT>

Only canonical catalog.json is written. Compare-and-swap rejects different prior bytes; exclusive lock, same-directory temporary file, file fsync, atomic replacement (directory fsync on non-Windows). Candidate sources are rechecked. Lock cooperates with asset publication; manual editors are outside the protocol. Do not change shared catalog after freeze. On crash or stale lock, inspect and preserve current bytes/journal; never force overwrite. A source history that cannot be faithfully preserved blocks automated publication.

## 4. Freeze binding

Legacy no-catalog projects may still use original plan. When a catalog exists or test changes were applied, plan.json must include knowledge_binding: schema_version=1, mode (catalog/full_analysis), catalog_sha256 (actual hash or null), scope, view (current/target), feature_ids, requirement_ids, review (direct run file), review_sha256, extra_inputs (nonsecret project-relative filenames), asset_records (all asset-change-*.json names from this run).

The actual independent scope review JSON has schema_version, decision, reviewer, provenance, scope, view, feature_ids, requirement_ids, catalog_sha256, mode, unknowns_reviewed, scope_complete, reason, evidence (separate direct run file), evidence_sha256, extra_inputs, extra_input_sha256 (path -> reviewed actual hash), asset_records. Bind exact scope, catalog, extra inputs, all synchronized tests, actual risk and exclusions. Unknown scope must expand or block. Catalog mode requires active selected features and all their effective obligations in plan requirements; source and test mappings must not be stale. full_analysis explicitly bypasses catalog reuse, not known authority conflicts or mandatory coverage; when a catalog exists, include the relevant features and obligations required by stage31.md, together with full independent analysis. Without a catalog, full_analysis may bind reviewed extra inputs if needed. A corrupted or conflicted catalog cannot silently pass via fallback: resolve it first.

    python <skill>/scripts/assets.py binding --root . --run-id <id>
    python <skill>/scripts/verify.py freeze --root . --run-id <id>

The freeze/run/gate/reuse-check flow checks catalog/selected source hashes (even ignored), reviewed extra file identity, review evidence, applied records and renewed test mapping. No catalog mode without required authority. A pending sync blocks freeze. Existing strict gate thresholds, native evidence and real independent review remain. Changed input after freeze blocks old acceptance, preserve original failure and use new run. No fresh PASS from reuse-check. Historical old runs without a catalog still use old evidence protocol; after adding a catalog, prior no-binding runs cannot be reused.

Stage 3.1 adds structural scope binding, explicit recovery, historical locators and advisory discovery cache. Actual runtime identity, comprehensive feature-operation proof, semantic reachability of assertions and cross-host measurements remain pending. Do not reduce test scope for Token budget.
