# Autonomous test design and independent plan review (v0.4.0)

## Authority and sequence

Approved business requirements, effective historical amendments, contracts, constitution and explicitly approved decisions define expected behavior. Generated tests, tasks, existing scripts, implementation and actual UI behavior are evidence/candidates, not automatic truth. Resolve conflicts against authoritative sources; flag unresolved business rules, do not invent expected results. A test can be rejected before freeze; an approved obligation cannot be discarded. Preserve original specs and candidate artifacts; make test-only changes or create separate replacement tests. Do not silently weaken existing assertions. If the old test is invalid, record why and select the replacement explicitly rather than suppressing a real failure.

1. Independently extract atomic obligations and expected outcomes before relying on existing test assertions. Inventory current/related/core/exploratory journeys, Git impact, API/data/permission/state and historical assets. For Web projects follow browser-first.md regardless of Spec tests. Use the actual development environment.
2. Inspect all relevant generated tests (spec scenarios, tasks, quickstart, bug tests), existing automation and historical regressions. Record source file and section/line/testcase locator, candidate ID and relevant obligations. Review business/expected correctness, coverage, actual operation, assertion strength (would it fail on a defect?), data, regression, feasibility and duplication. Record zero candidates with a reason; do not silently omit sources.
3. Assign each candidate keep (valid), improve (incomplete), replace (wrong method/expectation), merge (redundant), exclude (out of scope or invalid/redundant with replacement) or unresolved. For in-scope obligations retain equivalent or stronger executable coverage; no deletion of approved requirements. Use independent approved expectation basis, not observed output as oracle. Generate new cases for gaps, negative/boundary/permissions/state/data, impacted features, actual browser and core smoke. Preserve reusable automation in project test directories. Do not run known-invalid candidate assertions as mandatory acceptance jobs; select corrected cases before freezing. Keep separately documented legacy test failures visible.
4. Create the final human-readable business plan and machine-readable matrix. Show concise candidate dispositions and business test table before final execution. Use a separate reviewer/context to check candidate inventory, expected outcomes, scope, assertions, exclusion reasons, executable steps, regression and browser coverage, including approved requirements not found in generated tests. Record independent provenance and specific findings/resolution. If not independently approved, report BLOCKED; safe exploration/diagnostics may continue separately without claiming final acceptance. No automatic acceptance of an ambiguous obligation.
5. Freeze only after approval. Execute existing verify.py workflow. If a genuine failure occurs, preserve it and report; never delete/reinterpret tests or lower thresholds after results. If design needs legitimate revision, document why, retain old evidence and create/review a new run; never convert a confirmed product defect to a test defect without authoritative basis.

## Required run artifacts

- test-case-review.md: all candidate sources, review dimensions, dispositions and reasons, before/after assertions for changes, replacement mapping, excluded tests and preserved coverage.
- test-plan.md: readable business scope, actual user actions, expected results, test data, UI/API/DB assertions, regression, risks, tools and executable case IDs.
- test-matrix.json: structured inventory, dispositions, final cases, obligation coverage, and review decision; see assets/test-matrix.example.json.
- test-plan-review.md: distinct reviewer, provenance, review findings, disposition/coverage challenge, corrections and final decision. Do not just write "approved". Review must precede freeze.

The matrix sources use project-relative real file paths and locator, kind (spec/contract/history/existing-test/implementation/impact/exploration/policy), candidate_count and no_candidates_reason if zero. For exploratory/impact observations cite actual project sources and document the observation in the MD files. Cases have unique IDs and native job/case pairs, title, steps, expected, assertion, reason, origin (reused/modified/new), source_ids. All native cases referenced by plan requirements/scenarios/regressions and browser cases must be represented exactly once. Every obligation has an exact coverage row; same case can cover multiple obligations. Candidate rows have source_id, locator, title, action, reason, obligations (group/id), final case_ids; exclude requires exclusion_reason (out-of-scope/redundant/invalid). In-scope invalid/redundant exclusions require replacement. Keep references reused cases, improve/replace reference modified/new cases. New cases need source basis and rationale. Record all obligations a candidate covers, including those replaced; unresolved blocks freeze. Empty candidate inventory is valid only with source-specific zero reasons and independently reviewed complete inventory.

The pre-execution review object requires APPROVED, zero open blockers, different designer/reviewer identities and all named checks true. The final post-execution review separately requires a reviewer identity distinct from the test designer, explicit session/context provenance and newly created evidence outside the four frozen pre-execution design artifacts. Identity and provenance are declared facts, not cryptographic proof of a genuine independent agent/session; if independent context is unavailable, strict acceptance remains BLOCKED. The runner checks structure, paths, counts, exact coverage and hashes the four design files plus cited source files (including ignored sources). Requirements need an authoritative Spec/contract/history/policy source; report actual case origins and dispositions. It cannot prove that all sources were discovered or business expectations are correct. Do not claim those from JSON alone. Existing v0.3 plans require regeneration; init/doctor unchanged.

## Business outcomes

For a critical write or denial, identify a plausible defect that could leave the old test green. Use observably different inputs and compare the result with an independent approved expectation. For a changed field also check a protected neighbor and a downstream read. For a rejected operation verify unchanged state. For retries count actual side effects. Choose only applicable checks. Keep the regression in native project tests. Prove it fails on a controlled bad observation or a safe pre-fix build and passes on the correct control. Never alter the business application to inject a fault during acceptance.

If native assertions are weak, extend the native test or bind an independent comparison to the matrix case. Example for editing a PO while preserving a carrier PRO:

```json
"outcome": {
  "artifact": "edit.json",
  "distinct": [["before.po", "input.po", "before.pro"]],
  "same": [["input.po", "read.po", "db.po"], ["before.pro", "read.pro", "db.pro"]],
  "equals": {"http": 200, "rows": 1}
}
```

Add edit.json to the same job's artifacts. During this run the native test must capture one JSON file per case from real observations, using its exact JUnit identity. Example shape only:

```json
{"case":"Order::edit","values":{"before.po":"P1","input.po":"P2","before.pro":"C1","read.po":"P2","db.po":"P2","read.pro":"C1","db.pro":"C1","http":200,"rows":1}}
```

Use flat scalar fields or bounded arrays of scalars, stable synthetic IDs and consistent types. Keep secrets out. The gate checks artifact identity and integrity. Missing or ambiguous inputs block. The optional distinct groups guard fixture validity. Each required same group compares actual fields, optional equals binds reviewed literal expectations. A confirmed discrepancy fails even with passing JUnit. The gate cannot establish that observations came from real operations. Independently inspect the native driver, data origin and evidence. Never substitute hand-authored values for actual output.

For a reviewed sequence, keep duplicates and compare in order. `counts` checks lengths including zero, `ordered` requires a nonempty reference with a reviewed length. For approved round-once totals, `sum_half_up` adds exact signed decimal strings, rounds the sum once at `places` (0–6) and compares the stored amount. Use a separate native oracle for other policies. Example additions to the same outcome object, retaining `same`:

```json
{
  "counts": {"input.stops": 4, "debits": 1, "denied.events": 0, "quote.lines": 3},
  "ordered": [["input.stops", "manifest.stops", "db.stops"]],
  "sum_half_up": [{"parts": "quote.lines", "total": "db.total", "places": 2}]
}
```

Use a reviewed reference independent of the output. Compare submitted and stored lines too. Arrays allow at most 512 scalar items each, within the 128 KiB artifact limit. Capture after the required persistence/settlement window. Do not call an incomplete observation a product defect. The terminal preview lists the first eight nonpassing checks and up to two field groups each. The local report retains all groups.

### Generate challenging inputs once

For a signed, proportional fee rounded once per group, run `python <skill>/scripts/business_checks.py --fee-rate 0.125 --places 2` with the approved multiplier and scale. A rate of 12.5% means 0.125. The result is at most 15 examples using exact integer arithmetic. Each row contains input amounts, the expected fee, and whether line-by-line rounding would differ. Use as data in a single native parameterized test. Run actual writes and reads. Check signed totals numerically and verify row presence separately. Do not apply these examples to incompatible rates, scales, currency limits or rounding policies.

For a scoped state change, create the same reference in two legitimate scopes. Advance A, then B from its own earlier version, then try A's stale and future versions. Check both snapshots, history and events after each step. Use approved identifiers whose case, space or punctuation could collide after normalization. For ledgers, test the same lines in two orders and two query windows. Check that a read leaves all stored rows unchanged, including those outside the requested window.

For an inclusive booking-date cutover, append `--cutover YYYY-MM-DD`. Use its `calendar.before` and `calendar.from` dates to challenge year boundaries, leap days and adjacent dates in the approved range. Apply the independently approved rate for each period. Exclude calendar examples outside the product lifetime. The `fees` array uses only the supplied rate.

Use `--boundaries` alone or with the fee options. Adapt the generated data to valid limits and formats. For the three columns in `keys`, map scope, business identifier and a non-unique neighbor. Compare after each operation against an independent model keyed by the approved identity. Include both charges and refunds sharing the neighbor. Exercise applicable quantity magnitudes, adjacent and separated repetitions, restarts and failures mid-transaction. An unapproved domain assumption is a question for review. It cannot establish a defect.
