# Initialization and diagnostics (v0.2.1)

## User modes

- init: explicit permission to prepare project test dependencies and test-only configuration within repository policy. No feature acceptance, application logic changes, global installs, elevated permissions, container pulls/starts without reviewed isolation, production connection or external real effects. Follow host approval requirements.
- doctor: read-only project diagnostics, no package install, configuration edits, background service startup or data writes. READY is readiness only. Actual test results still require the verification runner.
- feature acceptance: requires static preflight before startup and fresh applicable runtime probes after safe service startup; if missing tooling or unsafe environment, BLOCKED and recommend init. Do not use READY as acceptance evidence.

## Init workflow

Read [tool-first reporting contract](tool-report.md) and the bundled tool catalog before starting. First perform read-only discovery and dependency inspection, publish the tool checklist to the user, then continue initialization. The final response must begin with the refreshed checklist even when blocked.

1. Read repository instructions, Spec Kit layout, Git status, project manifests, lockfiles, runtime versions, build wrappers, workspace/monorepo layout, existing CI and test commands. Resolve actual module boundaries and package manager. Run the bundled inventory; it never loads project code.

       python <skill>/scripts/setup.py inventory --root .

   Inspect the full tool catalog in the inventory output (or the bundled JSON directly if inventory cannot run). Classify each candidate for the current project, inspect installed/resolved dependencies and actual executable versions without installing anything, and send the initial tool table now. Only after this user-visible table may you run:

       python <skill>/scripts/setup.py init --root .

   The init script creates a draft config only if absent. Existing files remain untouched. If Python or Git is missing, stop and give installation guidance; use trusted local executables. The agent, not the script, performs dependency resolution and installation.

2. Determine required capabilities for this project (unit, integration, API, real browser, database, regression, changed-line/branch coverage, core mutation, architecture/security/performance when required). For every omitted capability record a concrete project-specific reason and applicable policy. Unknown stack or missing mandatory tools blocks; no broad install-everything policy.

| Stack | Reuse or add compatible test-scoped tools |
| --- | --- |
| Java Maven/Gradle | JUnit (existing version compatible with Java/Spring), Spring Boot Test or equivalents, JaCoCo or existing coverage, PIT for applicable mutation, ArchUnit as applicable, SQL/JDBC or REST Assured as appropriate |
| Node/TypeScript/Vue/React | Existing Jest/Vitest/node:test, coverage provider, Playwright for browser/API, existing SQL clients; Stryker if applicable |
| Python | unittest/pytest, pytest-cov/coverage, existing API/DB tooling, Playwright where applicable |
| .NET | Existing xUnit/NUnit/MSTest, Microsoft.NET.Test.Sdk, coverage provider, Playwright or equivalent, Stryker.NET if applicable |
| Go | go test, coverage tools, httptest, DB clients; browser tests if Web UI |
| Other/mixed | Native tools per module; do not assume package manager or unsupported runtime |

3. Inspect resolved versions and compatibility against actual runtime/build tool constraints and authoritative documentation. Preserve existing framework choices and lockfiles. Use explicit reviewed versions, native wrapper or package manager, test-scoped dependencies only. For example, use the existing Maven/Gradle build to configure compatible plugins; for npm projects add the selected pinned Playwright dev dependency only when needed and use its installed CLI to install the required browser. Respect pnpm/yarn workspaces; never substitute npm by default. Do not blindly run npx with an unpinned package or remote install script. Review Git diff after each install; stop on unrelated changes or incompatible resolution. Do not change production dependencies just to get tests working.
4. Complete .specify/verification/config.json. Record environment identity and approval basis, startup/health/cleanup commands, actual test command argv, capability applicability, required diagnostic probes and their expected meaning. No credentials in config. Prefer test-only config or environment variables. Use approved disposable or isolated DB/schema/accounts, sandbox external services, and explicit service ownership. Test scripts must validate actual target identity before any writes. Do not infer safety from localhost alone.
5. For existing v1 config: retain all original fields, commands, quality thresholds and approval history; explicitly review safety for this run, add readiness fields from v2 example, set version=2 after review. Never overwrite unrelated or unknown fields; show changes. Repeated init reuses config and existing dependencies, installs only confirmed missing components, and never lowers quality gates.
6. Populate readiness.capabilities (id, required, reason, probe_ids) and readiness.probes (id, kind, argv, cwd, timeout). Every applicable capability requires probe IDs; include actual version/runtime compatibility checks, resolved dependency checks and real smoke checks. Include the runner prerequisites in inventory. Read-only probe examples: existing wrapper version, installed browser launch against about:blank, project-supported health GET, or safe isolated read-only fixture query. A command that merely echoes success is invalid. A browser launch alone does not prove application connectivity. Use trusted project paths/commands. Do not send credentials in argv.
7. Review explicit isolation and approved commands before running probes. Init may start required services using approved startup steps, then run a real smoke test in the isolated environment (UI/API/DB as applicable) with real assertions. Prefer native test tools with recorded exit status and reports; never mark success on install alone. Clean up only owned resources and preserve test fixtures/scripts. Doctor may probe already-running approved services; if stopped, report BLOCKED for runtime readiness, recommend init or approved manual startup.
8. Set assessment_complete=true only after a complete applicability inventory is reviewed. Use:

       python <skill>/scripts/setup.py doctor --root .
       python <skill>/scripts/setup.py doctor --root . --probe <id>
       python <skill>/scripts/setup.py doctor --root . --probe-all

   Each --probe invocation runs exactly one reviewed command. After explicitly reviewing every required probe, use --probe-all for one-shot execution and aggregate READY/BLOCKED; alternatively run every required probe separately. The default doctor only checks structure and lists pending probes. It deliberately returns BLOCKED if executable readiness is unproven. Combine actual outcomes in the current agent session: READY only if inventory, approval, config, all required probes and applicable real smoke checks pass. Otherwise BLOCKED with specific reasons. No persistent readiness certification or reuse of stale success.
9. Report the refreshed tool checklist first, followed by project status, isolation/runtime smoke outcomes, changed files and blockers/next actions. Distinguish tool readiness, project readiness and feature acceptance. A clean init is not proof of feature correctness.

## Config readiness example (illustrative, not runnable)

```json
{
  "assessment_complete": false,
  "capabilities": [
    {"id": "browser", "required": true, "reason": "Web UI", "probe_ids": ["browser-launch"]},
    {"id": "mutation", "required": false, "reason": "Approved exception reference", "probe_ids": []}
  ],
  "probes": [
    {"id": "browser-launch", "kind": "smoke", "argv": ["REPLACE_WITH_REVIEWED_COMMAND"], "cwd": ".", "timeout": 60}
  ]
}
```

Do not copy placeholder argv into execution. Every probe is declared, individually reviewed, and run with shell=False. Never run --probe-all before reviewing every command. For Windows wrappers use the correct executable or explicitly reviewed trusted shell wrapper. The script cannot prove a command is read-only, validate package compatibility semantics, inspect secrets in ignored files, or enforce network isolation; the agent must verify before invoking. Probe output is discarded to avoid leaking secrets; use separately sanitized native evidence where needed. No stored results are treated as current readiness. No automatic service management or universal dependency installer is provided.

## Diagnostic output

Start with the same complete tool checklist as init. Then list READY/BLOCKED per capability, actual probe exit codes and missing checks, and overall READY/BLOCKED. Do not claim READY from inventory alone. If doctor cannot safely execute the required runtime check, report BLOCKED even if components appear installed. Use existing project policies when stricter.
