# Post-test automatic manual continuation (FR-124)

Default off. The explicit invocation of the compatible speckit-ext-test 0.4.1-dev preview is the only automatic continuation entry point. The manual Skill (v0.1.0-dev) and companion test handoff (v0.4.1-dev) are merged into the repository main branch as development previews. The test evidence format remains v0.4.0. Both Skills must be installed at compatible reviewed revisions. Actual Agent-session continuation in Codex, Antigravity and Grok Build remains unverified. No core Spec Kit modifications, background service, implicit test invocation, or automatic Git finish.

## Configure before explicit testing

In the existing project-local .specify/manual/config.json, merge the following settings (preserve other configuration):

    {
      "auto": true,
      "post_test_auto": true,
      "post_test_targets": {
        "023-order-export": ["023-order-export"]
      }
    }

Keys must match the exact target stored in the test gate, values are actual approved Spec IDs. Multiple Specs can be mapped to a target only after scope review. Unknown mapping blocks automatic continuation; a completely excluded mapped scope skips; a mixed excluded/enabled scope blocks until reviewed separately. Existing global settings alone cannot authorize automatic continuation. Configure and initialize before running the explicit test; changing effective policy after binding invalidates it. The optional after_implement Hook defers to explicit test completion when both project switches are true.

## Flow

1. User explicitly invokes speckit-ext-test for the feature/bug/module/full scope. Test runs its normal actual acceptance, writes report, completes its own cleanup. Only current PASS may continue. init, doctor, no args, FAIL and BLOCKED never start manual work.
2. The test Agent resolves the trusted installed manual Skill (no automatic installation) and calls:

       python <installed-manual>/scripts/post_test.py --project <root> --run-id <id> --target <exact-target> begin

   READY_FOR_MANUAL binds exact current test evidence and records a unique in-progress claim. The Agent then continues in the same invocation with the full manual workflow using mapped Specs, preserving test scope and all quality gates. SKIPPED_POLICY means no automatic work. ALREADY_COMPLETED is returned only after rechecking previous outcome. BLOCKED_IN_PROGRESS stops automatic replay. A claim does not prove execution or manual delivery.
3. Use normal check/export --test-run and --test-target. Require actual reviewed content, all configured output formats, and final delivery_review.py --check for each. If no customer impact, record an actual reviewed impact rationale instead of delivering.
4. Record an internal reviewed outcome with post_test.py --project <root> --run-id <id> --target <exact-target> complete --plan <reviewed-outcome.json>. Required fields: reviewed=true, reviewer, impact_evidence {path,sha256}, result=REVIEWED_MANUAL or NO_IMPACT. For REVIEWED_MANUAL include chapter_ids and manifests mapping each configured format to its actual reviewed delivery manifest path; all manifests must cover the exact selected chapters and same test run/target. For NO_IMPACT omit chapter_ids/manifests. If an affected feature is deleted and no deliverable chapter remains, do not misclassify it as no impact; retain a blocked outcome for explicit review. No automatic merge or publish.
5. Report original test status and manual outcome separately. Manual failure leaves original test PASS intact and blocks manual handoff.

## Interruption and safety

Claims are stored in .specify/manual/post-test. A lock inside the existing verification run serializes claims without altering the upstream Git snapshot. If interrupted, inspect actual work and test freshness; explicitly resume the manual workflow using the existing claim and record its reviewed outcome. Do not delete a claim or lock just to restart. Stale lock recovery requires checking there is no running process. No customer delivery or Git action is authorized by this helper alone. It verifies mechanical evidence, not actual independent semantic review.

## Acceptance

The helper regression covers disabled/excluded scopes, unknown target, non-PASS, duplicate/in-progress claims, reviewed no-impact and missing format manifests. The pinned v0.4.0 real browser fixture is extended to exercise the same dispatch helper against genuine test gate output. Actual automatic Agent continuation in Codex, Antigravity and Grok Build, and a real business project with the compatible companion Skill remain to be executed. Both PRs are development previews, not released versions.
