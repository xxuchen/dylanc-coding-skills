# Development environment policy

## Default: reuse the development environment

- Use the project's effective non-production development configuration, startup commands, frontend/backend endpoints, database, schema, cache and other services. Development and testing may use the same resources. No separate test database/schema, Docker instance, dedicated account or isolation approval is required simply for testing.
- Existing v2 config without environment.mode is interpreted as development. Legacy approved=false, an empty approval_reference or a generated name of isolated-test do not imply a mandatory isolation policy. Keep the actual configured addresses, commands, thresholds and custom fields; do not overwrite developer configuration or blindly change profiles.
- Optional environment.mode=isolated-test is for an explicit project/user isolation requirement. In this mode retain the existing approval gate. Honor stricter repository policy; never silently bypass a genuine project requirement.
- Do not connect to production. Check the actual active profile, effective database/service identities and credentials scope; do not infer from localhost or a profile name alone. No real billing, dispatch, email or other external actions; use approved external sandbox/contract simulation where relevant.

## Init and doctor: check availability

- Inventory tools first; check installed versions, dependency resolution and compatibility. Reuse installed project tools.
- Init may start the existing development services as needed and perform real connectivity, health and smoke checks. Doctor is read-only and does not start services. For databases use a safe connection/read-only query for readiness; no need to create a second database or schema.
- A shared dev/test database and missing isolation approval are not blockers. Report actual missing tools, failed/unverified required probes or unsafe effective targets. Separate local tool readiness from application/service readiness. Do not enforce feature coverage or mutation thresholds as an initialization gate. Full feature acceptance is a separate command.

## Feature acceptance

- Run applicable real UI/API/DB tests against the existing development environment. Use uniquely identifiable test records, targeted fixtures and transaction rollback where supported. Clean up only records/resources created by the run; never truncate, reset or overwrite unrelated development data.
- If a particular destructive or externally side-effecting test cannot safely run on the existing setup, use a safer test method or report that specific check BLOCKED; do not block all safe checks. No bulk cleanup, irreversible migration or production execution.
- Record actual environment and evidence in plan/report/review. Keep existing acceptance quality gates and independent review requirements. The environment_safe check verifies target safety and data protection, not the existence of a separate database.

The script checks declared mode and executes reviewed probes; it cannot independently prove the real target is non-production or a command is safe. The agent must inspect actual effective settings. No new general approval is required in development mode.
