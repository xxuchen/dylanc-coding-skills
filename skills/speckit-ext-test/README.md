# speckit-ext-test

Spec-driven automated acceptance / 规格驱动自动化验收

Version 0.4.2-dev — autonomous test design review and browser-first acceptance; mandatory real browser acceptance, tool-first reporting and shared development environment; real client/project validation pending.

## Install and invoke

Copy this whole directory into the agent's skill directory (see [repository installation](../../README.md)), or from PowerShell/Bash with Node.js/npm:

    npx skills add xxuchen/dylanc-coding-skills --skill speckit-ext-test -g -a codex antigravity

Codex: `$speckit-ext-test 订单导出功能`; Antigravity/Grok Build: `/speckit-ext-test 订单导出功能` where the client exposes skill slash commands. Fallback: explicitly ask the agent to use speckit-ext-test. Examples:

    $speckit-ext-test 023-order-export
    $speckit-ext-test bug=tracking-actor-dropped
    $speckit-ext-test 全量回归

Only explicit invocation is supported by the workflow. Codex policy disables implicit invocation; other clients rely on their own dispatch behavior and the explicit-request guard. No Spec Kit Hook is installed. An optional project-authorized manual continuation runs only after successful explicitly requested acceptance; default off. See [post-test manual handoff](references/manual-handoff.md). No official commands are replaced. This is a community Skill, not an installable Specify CLI extension.

## First-time setup / 项目初始化

In the project, explicitly invoke:

    $speckit-ext-test init
    $speckit-ext-test doctor
    $speckit-ext-test 订单导出功能

`init` inventories manifests, reuses installed tools, adds only required compatible test dependencies with the native project package manager, reuses the existing non-production development configuration/services and performs actual availability checks. `doctor` is read-only and reports READY/BLOCKED with actionable missing components. It never installs dependencies. It may run reviewed read-only live probes against already running services; acceptance starts approved services before live readiness checks. Acceptance never silently installs tools. See [setup workflow](references/setup.md) for supported stacks, safety, migration and diagnostic commands.

Both init and doctor report the complete tool checklist first (requirement level, actual installation status, version/evidence, and action), then project status. Init publishes a preliminary checklist before changing dependencies or configuration, and refreshes it in the final response. See [reporting contract](references/tool-report.md) and [tool catalog](assets/tool-catalog.json). Local tool readiness is separate from real application readiness.

## Browser-first Web acceptance

Web projects must execute real Playwright current-feature, impacted regression, core smoke and exploratory scenarios even when Spec only defines unit/API tests. See [browser-first workflow](references/browser-first.md). The gate requires native JUnit, unique fresh trace/screenshot evidence and planned HTTP responses per browser case. Prefer headed locally, headless in CI. Old run plans must be regenerated; existing init configuration is retained.

## Autonomous test design

Before final execution, inventory and review candidate tests, keep/improve/replace/merge/exclude with rationale, generate additional tests, and independently review the complete plan. Four required files are frozen with the plan. See [test design review](references/test-design.md). Existing run plans must be regenerated; initialization config is unchanged.

## Prerequisites and artifacts

- Git and Python 3.10+ for the evidence runner; application-specific test frameworks and a usable non-production development or test environment for real checks. Dev/test may share the database, schema and configuration; no isolation approval is required in default development mode. See [environment policy](references/environment-policy.md).
- Run explicit init before acceptance; see assets/project-config.example.json. Existing v1 configurations are preserved and migrated explicitly. A unique run plan is frozen after test design, before real execution.
- Artifacts: .specify/verification/runs/<run-id>/ with plan, snapshot, job logs, JUnit XML, review, metrics, gate.json and report.md. Keep raw artifacts local and free of secrets. Test assets remain in project test directories.
- PASS / FAIL / BLOCKED. Independent design/review, real UI/API/DB as applicable, regression, coverage and project risk gates. Missing evidence blocks strict PASS.

## Verify the runner itself

    python -m unittest discover -s skills/speckit-ext-test/tests -v

This synthetic fixture suite tests evidence checks, not actual application correctness or agent behavior. Real installation, Windows/Linux compatibility and independent agent orchestration need pilot validation. The runner is not a sandbox or trusted attestation system. See references/quality-gates.md for limits.

## Cloud validation / 云端验证

[GitHub Actions](https://github.com/xxuchen/dylanc-coding-skills/actions/workflows/speckit-ext-test.yml) runs Windows/Linux self-tests and real browser/API/SQLite fixtures with injected defects and missing evidence. See [CI scope and local reproduction](../../ci/speckit-ext-test/README.md). Actual run results determine validation status; independent Agent and consumer-project pilots remain separate.

## Official references

[Spec Kit](https://github.com/github/spec-kit) · [Bug workflow](https://github.github.com/spec-kit/guides/bugfix.html) · [Codex Skills](https://developers.openai.com/codex/skills) · [Agent Skills](https://agentskills.io/specification) · [Playwright](https://playwright.dev/docs/intro)

MIT, see LICENSE.

## Git finish evidence reuse

New strict PASS runs include an optional HEAD-independent content identity. The installed runner supports `python <installed-test-skill>/scripts/verify.py reuse-check --root <project-root> --run-id <exact-run-id>`. It is read-only and returns REUSE_CANDIDATE only if the committed clean working content and original reviewed evidence match. This does not relax strict run identity, certify external inputs, or run tests again. Missing, legacy or ineligible evidence requires fresh applicable verification. Upgrade both test and Git finish skills to use the bridge.
