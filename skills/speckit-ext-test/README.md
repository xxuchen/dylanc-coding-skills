# speckit-ext-test

Spec-driven automated acceptance / 规格驱动自动化验收

Version 0.1.0 — initial implementation; real client/project validation pending.

## Install and invoke

Copy this whole directory into the agent's skill directory (see [repository installation](../../README.md)), or from PowerShell/Bash with Node.js/npm:

    npx skills add xxuchen/dylanc-coding-skills --skill speckit-ext-test -g -a codex antigravity

Codex: `$speckit-ext-test 订单导出功能`; Antigravity/Grok Build: `/speckit-ext-test 订单导出功能` where the client exposes skill slash commands. Fallback: explicitly ask the agent to use speckit-ext-test. Examples:

    $speckit-ext-test 023-order-export
    $speckit-ext-test bug=tracking-actor-dropped
    $speckit-ext-test 全量回归

Only explicit invocation is supported by the workflow. Codex policy disables implicit invocation; other clients rely on their own dispatch behavior and the explicit-request guard. No Spec Kit Hook is installed. No official commands are replaced. This is a community Skill, not an installable Specify CLI extension.

## Prerequisites and artifacts

- Git and Python 3.10+ for the evidence runner; application-specific test frameworks and a safe isolated environment for real checks.
- First invocation discovers project configuration; see assets/project-config.example.json. A unique run plan is frozen after test design, before real execution.
- Artifacts: .specify/verification/runs/<run-id>/ with plan, snapshot, job logs, JUnit XML, review, metrics, gate.json and report.md. Keep raw artifacts local and free of secrets. Test assets remain in project test directories.
- PASS / FAIL / BLOCKED. Independent design/review, real UI/API/DB as applicable, regression, coverage and project risk gates. Missing evidence blocks strict PASS.

## Verify the runner itself

    python -m unittest discover -s skills/speckit-ext-test/tests -v

This synthetic fixture suite tests evidence checks, not actual application correctness or agent behavior. Real installation, Windows/Linux compatibility and independent agent orchestration need pilot validation. The runner is not a sandbox or trusted attestation system. See references/quality-gates.md for limits.

## Official references

[Spec Kit](https://github.com/github/spec-kit) · [Bug workflow](https://github.github.com/spec-kit/guides/bugfix.html) · [Codex Skills](https://developers.openai.com/codex/skills) · [Agent Skills](https://agentskills.io/specification) · [Playwright](https://playwright.dev/docs/intro)

MIT, see LICENSE.
