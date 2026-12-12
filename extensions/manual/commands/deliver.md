---
description: Verify completed feature and generate or update customer operation manuals.
---

Read project .specify/manual/config.json and project instructions. If auto is false or missing, report SKIPPED for automatic invocation; for an explicit manual request use the standalone skill directly. Resolve the active feature from actual Spec artifacts and change scope; stop on ambiguity. Respect excluded_specs.

1. Confirm the standalone speckit-ext-test and speckit-ext-manual skills are installed and available. If not, report BLOCKED and do not install silently.
2. Use speckit-ext-test for the exact scope. Run real verification; require evidence of PASS on current implementation. Stop on FAIL, BLOCKED or missing/stale evidence.
3. Use speckit-ext-manual for the same scope and baseline; follow its full impact, generation/update, live checks and export workflow. Report SKIPPED only with evidence of no customer-visible impact. Do not claim delivery on structural checks alone.
4. If review or any mandatory delivery gate fails, stop and report. Do not run Git finish automatically. If complete, report handoff to speckit-ext-git-finish.
5. Check the project's after_implement hook ordering; avoid competing automatic commit/merge hooks before verification and manual generation.

No modification of Spec Kit core files or automatic external delivery. Never bypass the standalone skills' safety constraints.
