---
description: Consume existing verified test evidence and generate or update customer operation manuals.
---

Read project .specify/manual/config.json and project instructions. If auto is false or missing, report SKIPPED for automatic invocation; for an explicit manual request use the standalone skill directly. Resolve the active feature from actual Spec artifacts and change scope; stop on ambiguity. Respect excluded_specs. If project-local auto and post_test_auto are both true, report DEFERRED_TO_EXPLICIT_TEST_COMPLETION and stop this after_implement hook without writing anything. The explicitly invoked test Skill owns the opt-in post-PASS continuation; never start it here. Standalone explicit manual requests may still use existing test evidence.

1. Confirm speckit-ext-manual is available. Do not install or invoke speckit-ext-test from this hook, including init, doctor or acceptance. The test Skill v0.4.0 permits explicit user invocation only.
2. Resolve the exact approved test target and run ID from existing .specify/verification/runs artifacts. Require an unambiguous current PASS; if absent, failed, blocked, stale or superseded by a relevant failure, report BLOCKED and instruct the user to explicitly invoke speckit-ext-test. Before writing any manual source, bind that run with manual.py test-bind --run-id <id> --target <exact target>.
3. Use speckit-ext-manual for the same scope and baseline; follow its full impact, generation/update, live checks and export workflow. Require every affected chapter to bind that receipt; use --test-run and --test-target on check/export. Do not call the test Skill implicitly. Report SKIPPED only with evidence of no customer-visible impact. Do not claim delivery on structural checks alone.
4. If review or any mandatory delivery gate fails, stop and report. Do not run Git finish automatically. Before reporting completion, revalidate each requested format's final review receipt using delivery_review.py --check <manifest>. A missing or stale receipt blocks handoff. If complete, report handoff to speckit-ext-git-finish.
5. Check the project's after_implement hook ordering; avoid competing automatic commit/merge hooks before verification and manual generation.

No modification of Spec Kit core files or automatic external delivery. Never bypass the standalone skills' safety constraints.
