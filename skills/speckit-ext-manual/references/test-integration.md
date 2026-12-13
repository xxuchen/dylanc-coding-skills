# speckit-ext-test v0.4.0 evidence integration

## Invocation

The test Skill is standalone and explicit-only. Never trigger its init, doctor, test execution or dependency installation as a side effect of a manual request or Spec Kit hook. A test-backed delivery requires an existing current PASS for the approved target. If it is missing, stale, ambiguous, superseded by a relevant failure, FAIL or BLOCKED, report BLOCKED and tell the user to explicitly invoke the test Skill. Do not lower its acceptance gates.

1. Initialize the manual Skill and review the project configuration before test acceptance. Use existing development settings. The adapter supports the dedicated `docs/manuals` source and a delivery subdirectory within it; other layouts block test-backed delivery in this preview.
2. User explicitly invokes `$speckit-ext-test <exact feature>` (or the client-specific explicit command). Resolve the resulting run from `.specify/verification/runs/<run-id>/`, inspect the approved feature/Spec and baseline, and match the exact plan target. Do not select a run by timestamp alone.
3. Before any manual source, asset, config or Git changes, run:
   ```text
   python <installed-skill>/scripts/manual.py test-bind --run-id <run-id> --target "<exact gate target>"
   ```
   This reads existing files and writes only an internal receipt under `.specify/manual/test-bindings/<run-id>.json`. It does not run tests or mutate their evidence.
4. Use the test plan, reviewed matrix, plan review and executed browser cases as inputs for impact analysis and user-oriented operation instructions. Validate each instruction against actual UI and approved business rules. Run separate manual walkthroughs as necessary.
5. Every affected chapter's evidence JSON must retain its own real runtime evidence, reviewed content/asset hashes and manual snapshot. For a test-backed run add:
   ```json
   {
     "test_binding": {
       "run_id": "<run-id>",
       "target": "<exact gate target>",
       "sha256": "<actual SHA-256 of the receipt file>"
     }
   }
   ```
   Compute the SHA-256 using Python hashlib, PowerShell Get-FileHash, or another actual hash tool; do not use placeholders.
6. Run:
   ```text
   python <installed-skill>/scripts/manual.py test-check --run-id <run-id> --target "<exact gate target>"
   python <installed-skill>/scripts/manual.py check --id <chapter> --test-run <run-id> --test-target "<exact gate target>"
   python <installed-skill>/scripts/manual.py export --id <chapter> --format md --test-run <run-id> --test-target "<exact gate target>"
   ```
   Include every affected chapter in the selected scope. The project may enable require_test_binding before acceptance to require test receipts for all manual checks/exports. Standalone manual generation and legacy systems may use independent manual runtime evidence when project policy permits; a failed test-backed run must not be relabeled as standalone to evade a gate.
7. Report render review and Git handoff; do not commit, merge or deliver externally automatically.

## Snapshot and evidence contract

At bind time, reproduce the exact v0.4.0 test fingerprint (Git HEAD, staged binary diff, tracked and non-ignored untracked file content excluding verification runs). Compare it with freeze.json and gate.json. Validate plan hash, design files, reviewed source hashes, gate input hashes, per-job native artifact hashes, counts, independent review indicators and browser case mapping. Older/incomplete evidence is blocked. This is a structural consumer check, not an independent re-execution of the upstream acceptance runner or trusted attestation.

After binding, compare a projected fingerprint using only the additional dedicated manual-source/internal-evidence exclusions. Retain the test snapshot and immutable evidence hashes in the receipt; verify the manual config file hash, exact target and all upstream artifacts on every receipt check. A change to Git HEAD, staged business files, worktree business files, non-ignored new files, test evidence or reviewed source hashes invalidates the binding. Manual source/asset/output changes alone do not invalidate the binding. The upstream frozen fingerprint remains unchanged; this receipt does not modify or rerun the original gate. If a binding fails, explicitly repeat the test acceptance with a new run; never rewrite a receipt to conceal drift.

Never use the manual directory to store business code or approved test design sources. The current adapter only allows its default dedicated manual directory layout. Ignored project files and external runtime state remain outside Git fingerprint guarantees; verify them independently.

## Reuse of browser evidence

The gate provides browser_cases, with each passing case referencing a native screenshot and Trace ZIP. The adapter indexes screenshot candidates with hashes, case IDs, category, scenario/regression IDs and page URLs, validates the producing job's artifact hashes, and labels privacy and role/locale as unconfirmed. Use current/related/smoke/exploratory cases only where relevant to customer instructions. Check workflow state, role, locale, exact user-visible controls, screenshot freshness and privacy before reusing. Copy only reviewed sanitized assets to the manual source; never modify the original test screenshot or export a raw trace. A screenshot candidate is not proof that every manual step is correct. Capture new screenshots if a required step has no suitable candidate.

Read .specify/verification/config.json v2 environment values (mode, frontend_url, backend_url, startup_commands and health_checks) as discovery data. Reuse reviewed development endpoints and commands, not credentials in JSON. Confirm the actual running target and safety before startup or browser interaction; test completion may have stopped services and removed its temporary business data. Never implicitly execute the test setup runner. Reuse safe development resources; generate/clean up only this manual run's demo records.

## Verification boundary

No receipt proves real independent AI review, all business rules, or actual customer acceptance. Manual check reports EVIDENCE_PRESENT as a mechanical gate and semantic_status separately. Strict operation mapping requires actual reviewed browser execution evidence; a semantic PASS still does not certify final rendered delivery. Require real walkthrough, content/role/privacy review and rendered document checks before delivery. CI compatibility fixtures use disposable projects and synthetic review metadata. Real client and project verification remains required.
