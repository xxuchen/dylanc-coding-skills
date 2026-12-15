---
name: speckit-ext-test
description: Explicit Spec Kit feature, bug and regression verification. Reuse feature knowledge and native tests, update affected tests, actually run the application and independently review evidence.
---

# Spec-driven verification

Version: 0.5.0-dev (core workflow candidate; actual host evaluation pending).

Only run on explicit invocation. Python 3.10+, Git and existing project-native tools. Read project rules; approved Spec/decisions define expectations. Source, observations and old tests are evidence. Never alter business code, approved specs, production config, unrelated files or user edits; no automatic commit/merge/deploy. No production or real external billing/dispatch/email; shared nonproduction development database is allowed under the existing safety policy. Preserve first failures, protect assertions and execute current tests.

## Modes

- Empty: usage only.
- `init`: [setup](references/setup.md), [tool report](references/tool-report.md), [environment](references/environment-policy.md). Show complete tool inventory first, before changes; prepare only authorized compatible tools/config, refresh inventory in final output. Seed useful feature knowledge progressively, never require full project modeling.
- `doctor`: same tool-first references; read-only inventory and reviewed safe probes, no install/writes/startup. READY/BLOCKED, never PASS.
- Requirement/name/module, `spec=<id>`, `bug=<slug>`, `all` / 全量回归, optional base/environment: use acceptance below. Resolve ambiguous targets. Missing required tool: BLOCKED, suggest init.
- `maintain` / `maintain all` / `maintain <feature-id>`: same verification flow; prioritize changed/stale records and actual native regression. Report maintenance separately, no automatic background work or product fix.

## Default acceptance

1. **Understand the change.** Read [core workflow](references/core-workflow.md) and [workflow](references/workflow.md) scope rules. Resolve actual approved Spec, history and Bug outcomes. Query the lightweight feature index if useful; inspect its relevant source locators and actual Git differences. Include changed/new paths, dependent functions, shared contracts and historical regressions. Knowledge is advisory; unresolved conflict/material impact requires broader analysis or BLOCKED. No mandatory full catalog or redundant lifecycle bookkeeping.
2. **Prepare real tests.** Reuse native startup and test commands. Verify actual nonproduction endpoints, running build, account and DB/schema before writes. Use project-native startup and test commands. Web/UI impact requires real Playwright current-feature, related, smoke and exploration cases, plus actual API/DB evidence where relevant. Runtime identity binding is required only for an existing managed service scope or explicit project policy; see [runtime controls](references/runtime-controls.md). Use [browser-first](references/browser-first.md) for Web/UI impact: actual Playwright current feature, related, core smoke and exploration; real actions/assertions, JUnit, fresh distinct traces/screenshots, actual HTTP and applicable DB verification. No screenshot/page-load/mock-only success. Prefer headed where possible. Clean only owned resources, use native fixtures/transactions or exact identified records.
3. **Design and update.** Use [test design](references/test-design.md) and [quality gates](references/quality-gates.md). Independently derive approved expectations, review candidate native tests, retain/reuse, adjust affected drivers, preserve business assertions unless approved rules changed, supplement missing positive/negative/boundary/state/permission/data/related/risk scenarios. Review actual Git diff and preserve user edits. Use one current matrix and [structured output](references/structured-output.md) to derive original plan/documents. Use one independent pre-execution review session covering scope, actual test changes, environment and applicable quality; existing mandatory approval/evidence formats remain intact. Show business plan before execution. Set plan.core_workflow=true; do not lower or omit applicable canonical floors without exact approved policy. Update only useful feature-index records before freeze; no separate knowledge approval transaction in new projects.
4. **Execute and decide.** Start approved project using native tooling. Use `report.py prepare`, `report.py execute` (or original verify.py freeze/run), then a separate actual independent final review of scope, assertions, environment, raw reports and cleanup. The final reviewer identity must differ from the test designer; record the real review session/context provenance and newly created post-execution evidence outside the four frozen design artifacts. If no independent review context is available, strict acceptance stays BLOCKED. Use `report.py gate` and render as needed. Confirmed failure -> FAIL; missing required evidence/review -> BLOCKED; PASS only through existing gate. Do not reuse old PASS or silently skip failing jobs. Keep actual artifacts and failures.
5. **Report and reuse.** Business cases/results first, actual defects, coverage, uncertainty, environment, test assets, risks and cleanup. Retain original run evidence and native tests. Next run reuses relevant index/source leads and previous actual tests. Matching source fingerprints permit reuse of context only, never skip new execution. Read further references only when applicable.

## Compatibility and exceptional controls

If a legacy managed catalog (.specify/verification/knowledge/catalog.json) exists now or in the applicable baseline, a pending transaction exists, or project policy requires enhanced runtime identity, preserve its original constraints. Read the applicable [managed knowledge](references/project-knowledge.md), [reconciliation](references/reconciliation.md), [scope contract](references/stage31.md), [maintenance](references/maintenance.md) and enhanced runtime sections only as needed. Never delete a catalog, pending journal, approval or policy to bypass a gate. Do not create these enhanced mechanisms by default in new projects. Native/enhanced runtime proof remains mandatory for existing managed service scopes or explicit runtime-identity policy. Default new projects use actual native test artifacts and independent environment review. Actual test design and final review must be independent; no invented approval.

## Git finish

`verify.py reuse-check --root <root> --run-id <exact-id>` is the existing read-only evidence bridge, REUSE_CANDIDATE only for eligible clean matching content, reviewed scope and intact original PASS. Consumer verifies current environment/scope. No automatic Git operation.
