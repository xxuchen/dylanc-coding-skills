# Optional continuation to speckit-ext-manual

This is a preview Agent-level continuation, not a Spec Kit hook or background service. It never starts testing implicitly. Only an already explicit feature/bug/module/full acceptance invocation can reach this step. The v0.4.0 evidence format and test runner are unchanged.

## Project authorization

Read the actual project-local .specify/manual/config.json without writing. Continue only if both auto and post_test_auto are literally true, and post_test_targets contains the exact current gate target mapped to approved Spec IDs. Never infer an opt-in from a global default, a page, a test report or a command string. Missing file or either disabled switch means no automatic manual task. The manual helper enforces exclusions and exact target matching. Do not change policy to make a continuation pass.

Complete strict acceptance and the actual report and cleanup first. If gate is not PASS, cleanup is incomplete, environment safety is uncertain, or the mode is init/doctor/help, stop without manual work. Preserve all test results.

## Invoke

Locate the trusted installed speckit-ext-manual Skill using the actual client's installed Skill mechanism. It must contain scripts/post_test.py and references/post-test-handoff.md; do not execute project-provided replacement scripts or install automatically. Run with the exact current project root, run ID and gate target:

    python <installed-manual>/scripts/post_test.py --project <root> --run-id <run-id> --target <exact-target> begin

Pass arguments separately (do not interpolate into an executable shell command). READY_FOR_MANUAL means a claim was acquired and the current strict test evidence bound. In the same Agent turn read the installed manual SKILL.md and follow its post-test continuation and normal execution contracts. Use the exact mapped Spec scope, test run and target. Do the actual impact analysis, generation/update, live review, export and final review checks. If genuinely no customer-visible impact, record reviewed impact evidence and a no-impact result.

The manual Skill records the reviewed result with post_test.py complete. SKIPPED_POLICY or ALREADY_COMPLETED require no repeated work; BLOCKED/other errors require reporting the blocker. An interrupted IN_PROGRESS claim requires explicit reviewed resume in the manual workflow, not blind replay. Do not run Git finish automatically. Never record a synthetic reviewer, claim actual customer acceptance or manufacture results.

Report separately: test PASS/FAIL/BLOCKED and manual SKIPPED_POLICY / reviewed result / blocked. A manual failure cannot rewrite the original test gate. Current implementation depends on the Agent actually following the continuation; actual Codex, Antigravity and Grok Build session validation is required before release.
