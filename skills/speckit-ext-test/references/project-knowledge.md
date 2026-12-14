# Project verification knowledge

The catalog remains advisory; its query commands are read-only. Stage 3 provides explicit reviewed publication and freeze binding via [reconciliation](reconciliation.md). The catalog itself never creates approval, tests or PASS. For actual evidence-backed state see maintenance trust; candidate records alone are not FRESH/VALID. The existing acceptance workflow remains mandatory even when the catalog has no results. Use only after explicit Skill invocation.

## Progressive initialization (default)

After the tool-first readiness step, select 3–5 actual high-value features using approved business scope, real entrypoints and project risk (fewer if the project is smaller or safety/readiness limits the sample). Prefer an existing common workflow and a relevant negative/edge case. Do not invent features or make a full project catalog a prerequisite to acceptance. Reuse approved sources, native tests and real safe operation probes. For each seed capture stable feature ID/name, exact approved expectation locator, entrypoint/implementation locator, precondition, actual operation/interface/data evidence and related native test IDs. Record unknown or unverified facts explicitly. Use the existing reviewed publication path; no new file schema. Only execute safe sample operations under init authorization and document actual evidence; init reports readiness and sample status, never feature acceptance PASS. When full independent proof is available in a separately authorized maintenance run, use existing maintain record/trust for verified state. If not available, retain UNVERIFIED and continue with ordinary targeted acceptance. During later feature runs incrementally add affected features and revise stale records. Avoid scanning/reading unrelated source on every run; use prior reviewed candidates and paged lookup, expand on actual uncertainty.

## Discovery and scope

After the init tool table and existing safe readiness workflow, or before acceptance design where useful:

    python <skill>/scripts/knowledge.py scan --root . --limit 10
    python <skill>/scripts/knowledge.py scan --root . --spec-root docs/requirements --spec-root .specify/bugs --offset 10

Choose actual project layouts using repeated --spec-root flags (defaults specs, .specify/bugs, .specify/memory); spec.md and root AGENTS.md/constitution.md are additionally discovered by name. Git tracked and nonignored untracked files are scanned; regex-based page, API, CLI, schedule, message, module, test and requirement candidates are locators, not semantic discoveries or complete coverage. Ignored/generated/dynamic, oversized, unsupported and unreadable inputs may be absent. Never treat unknown or unmatched as unaffected. Paginate and inspect real source when necessary. Do not output sensitive filenames or source bodies to shared reports; all metadata requires review.

## Catalog

The shared design format is .specify/verification/knowledge/catalog.json (version 1, see assets/knowledge-catalog.example.json). An explicitly prepared candidate outside verification internals can be checked with --candidate path/to/file.json. Keep only reviewed metadata and stable IDs; no raw Spec copies, credentials, actual logs, traces, runtime PASS or inferred approval. Separate project knowledge from local run records. User/project policy decides whether to commit the catalog. Use reviewed publication before freeze as described in reconciliation.md; never overwrite manually or implicitly. Agent can propose metadata and review in an authorized run directory; read-only discovery remains available without a catalog. No background maintenance.

Each source has id, kind, project-relative path, start_line/end_line and sha256/locator_sha256. Use:

    python <skill>/scripts/knowledge.py fingerprint --root . --path specs/001/spec.md --start-line 12 --end-line 14

This verifies an existing nonblank UTF-8 locator and hashes whole file plus actual line fragment. A changed/missing source or locator becomes STALE even when text looks similar. This does not prove semantic interpretation. Source kinds are spec, contract, constitution, history, approval, review, design, task, implementation, test, observation, policy. Approval and review references must be separate actual project sources with approved meaning; a declared kind is not proof. Use authorized sanitized decision/review records, never fake them. If unavailable, mark DRAFT/CONFLICT or defer strict acceptance.

Requirements store stable id, atomic rule_key, explicit scope, declared state (DRAFT, APPROVED, PENDING_IMPLEMENTATION, CURRENT, RETIRED, CONFLICT), source_refs, approval_ref, review_ref and relations. An atomic obligation is separately recorded; partial replacement of a multi-condition requirement is represented by splitting into separately reviewed atoms first, not replacing a whole document. supersedes/retires must refer to the same atomic rule and scope; extends/conflicts record explicit related rules in the same scope. New version IDs are distinct, stable existing record IDs remain across rename/line movement after actual review. Current view uses CURRENT only, target view includes approved pending changes. Drafts never override approved candidates. Unresolved conflicts, stale applicable authority and competing terminal decisions block effective selection. The result is REVIEW_REQUIRED even with matching sources; independent semantic review and actual project approval still required. No inference from file dates, commit, checkboxes, source kinds or observed output. A retirement transition is an explicit approved tombstone with a single retires relation; RETIRED records are historical. Cross-scope changes require separately reviewed obligations.

Features store id, name, aliases, lifecycle ACTIVE/RETIRED/LEGACY_UNSPECIFIED, predecessors for reviewed split/merge lineage, requirements, source_refs, entrypoints (kind/source_ref), asset_ids, unknowns, details (preconditions/operations/interfaces/data/side_effects, bounded metadata arrays), review_ref. Use empty arrays plus explicit unknowns where not established. Legacy observations must not declare approved requirements; resolve authority first. Assets store native_key/path, requirement_ids/feature_ids, assertion_refs/driver_refs to actual test code and review_ref. Edges link features with explicit evidence source and levels 1–3; runtime evidence levels 4/5 are not granted here. Dynamic edges remain unknown. Operation knowledge is UNVERIFIED, tests UNREVIEWED or STALE, and runtime NOT_RUN until later real verification. Keep actual browser and independent review mandatory.

## Read-only commands

    python <skill>/scripts/knowledge.py validate --root .
    python <skill>/scripts/knowledge.py effective --root . --scope release-id --view current
    python <skill>/scripts/knowledge.py effective --root . --scope release-id --view target
    python <skill>/scripts/knowledge.py query --root . --target feature-id
    python <skill>/scripts/knowledge.py record --root . --kind features --target feature-id --limit 10
    python <skill>/scripts/knowledge.py audit --root . --spec-root specs

Query exact IDs, feature name/aliases, rule_key, source path or test native_key; one explicit relation hop, paginated results and omitted counts. Expand a single record via record (including operations, prerequisites and source IDs; arrays page with --offset), then resolve exact source locators and inspect source text as needed. Approval and review locators must not overlap; a current rule cannot replace a future pending rule. Audit flags unmapped entry/spec/test candidates, stale sources and missing authority/test associations; it is heuristic, not evidence of complete coverage. No result is a reason to exclude regression. Catalog unavailable or invalid -> continue original full analysis and record limitation; known approval conflict or missing necessary authority -> BLOCKED for affected strict acceptance. Use safe diagnostics separately.

All commands read project files and Git only; no business writes, changes to official Spec Kit files or automatic approval. The original strict gates remain in force. Stage 3 adds snapshot-bound inputs and controlled candidate synchronization; actual knowledge accuracy and runtime proof still require independent review and execution. Stage 4 must add actual operation and asset runtime verification. Actual Coding Agent loading and Token improvement remain to be measured.
