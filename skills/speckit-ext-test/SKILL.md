---
name: speckit-ext-test
description: Explicit Spec Kit feature, bug and regression verification. Reuse project tests, run real applications, check business outcomes and report evidence. Invoke only on request.
---

# Spec-driven verification

0.5.0-dev · Git, Python 3.10+ and project-native tools. Use installed script paths against the exact project root. Follow project rules. Never edit business code, approved specs, production configuration or unrelated work. No production, real dispatch/billing/mail, automatic fixes, Bug workflow, commits, merges or deployment. Shared development data is allowed. Protect user data, assertions and initial failures.

## Dispatch

- Empty input shows usage only.
- `init` / `doctor` use [setup](references/setup.md), [tool inventory](references/tool-report.md) and [environment](references/environment-policy.md). Show tools first. Only init may prepare authorized tooling. Save verified launch, login and test recipes, native regression paths and a small index. Doctor is read-only with reviewed safe probes, READY/BLOCKED only.
- Feature/name, `spec=<id>`, `bug=<slug>`, `all` or 全量回归 use the workflow below. Resolve ambiguous targets first.
- New lightweight projects use this same flow for maintenance. For this mode, bare `maintain` is equivalent to `maintain all`. For `maintain <id>` use the exact feature. Prioritize drift and report maintenance findings separately. Do not invoke `scripts/maintain.py` without an existing managed catalog.
- For managed catalogs (current or baseline), pending transactions or enhanced runtime policies preserve [existing controls](references/core-workflow.md#4-existing-candidate-installations). Never weaken them. Do not create them for ordinary new projects.

## Acceptance

1. **Locate once.** Run `python <skill>/scripts/preflight.py --root . --target <id-or-name> --base <confirmed-ref>`. Follow next_offset with `--offset`. For a known prior lightweight design add `--from-run OLD --run-id NEW` on page one only, with an empty new run directory. Review the draft anew. See [reuse and fallback](references/core-workflow.md) only as needed. No confirmed base means broaden scope. Check actual approved Spec, amendments, Bug history, targeted diffs, unknowns, contracts and downstream effects. Never dump entire trees, diffs or logs. Resolve uncertainty or BLOCKED.
2. **Challenge the change.** Identify what must change, what must stay unchanged and who may act. Trace at least one credible failure through real callers and side effects. Use distinct inputs. Prove the test would catch a plausible wrong result. For data changes compare request, readback and storage. For denials verify no side effects. Use [business outcome checks](references/test-design.md#business-outcomes) for weak native assertions, or equivalent native assertions with a negative control. Retain the regression. Never infer expected behavior from the implementation.
3. **Design.** Load only applicable sections of [scope](references/workflow.md#1-resolve-scope-and-baseline), [candidate review](references/test-design.md) and [quality gates](references/quality-gates.md). Web requires [real Playwright](references/browser-first.md) for current, related, smoke and exploration, plus actual HTTP and applicable DB checks. Reuse verified project commands, check environment/build/account and run required live probes before writes. Update only affected tests and index entries. Review the diff. Use [one matrix and plan.base.json](references/structured-output.md) with core_workflow=true. Independently review before execution. Preserve 90/85/80 floors unless approved before freeze.
4. **Execute.** In a fresh `.specify/verification/runs/<id>/`, use `report.py prepare`, show the business plan, then `report.py execute` (each with `--root . --run-id <id>`). Use [evidence_metrics.py](references/core-workflow.md#15-deterministic-evidence-helpers-avoid-ad-hoc-wrapper-scripts) for supported native formats. Re-run all required jobs. No cached PASS.
5. **Report.** Obtain a fresh independent final review with a reviewer distinct from the designer, actual provenance and new post-run evidence. Missing independence blocks strict acceptance. Run `report.py finish --root . --run-id <id>` once for gate and report. Preserve FAIL and BLOCKED, including nonzero exits. Report business defects, reproduction, expected vs actual, evidence, remaining risks, coverage and cleanup. Clean only owned resources. `verify.py reuse-check` remains read-only for Git finish.
