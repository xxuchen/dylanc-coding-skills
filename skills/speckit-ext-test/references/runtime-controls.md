# Runtime controls (stage 4 candidate)

These commands are internal helpers for an explicitly invoked Skill. Keep the real browser/API/DB scope, original quality gates and independent semantic review. Reuse the actual approved nonproduction development configuration; shared development DB is not by itself a blocker. Never create an identity endpoint by modifying business source without authorization, never start arbitrary production connections or real external side effects. When the project lacks a trusted identity adapter, record the limitation; required identity cannot be replaced by a static health response or by a guessed token.

## Runtime binding

Existing configuration remains untouched. A project may explicitly enable runtime_identity_required=true in .specify/verification/config.json (review any change). For candidate compatibility, legacy unbound runs still use the old protocol; they do not establish stage-4 runtime identity. To use runtime evidence, add plan.runtime_binding (schema_version=1, config_sha256, components, external_segments, review, review_sha256). Review actual launch arguments, environment, code/build inputs, targets and data side effects. For safety, the current adapter only supports explicit loopback HTTP URLs (IP address, explicit port, no credentials, redirects, query or fragment). External/shared remote targets need a separate supported, reviewed adapter. The HTTP adapter requires a real project implementation capable of returning challenge, build, config, target, instance and, for owned components, pid. Tokens are nonsecret SHA-256 identifiers. build is the canonical digest of the reviewed path-to-file-digest inputs; config binds the actual config file; target must be derived from real effective target (for example actual connected DB identity); instance should identify the actual running instance. Challenge is supplied dynamically by the probe and echoed. The adapter must derive values from actual runtime and independently reviewed evidence; an echo service or hardcoded claims cannot prove deployment, DB, or process identity. No credentials, sensitive identifiers, or low-entropy secret hashes in shared artifacts.

Each component has id, kind (frontend/backend/database/worker/cli), url, expected (build/config/target/instance), inputs (path -> SHA-256). Web plans require frontend and backend and frontend listener matches browser.base_url; configured DB identity requires database component. Optional launch = {argv, cwd, executable_sha256, startup_timeout, foreground_single_process}. Use absolute verified executable, exact argument array, reviewed existing cwd, timeout 1–120 seconds, true only for an actual single foreground process. No shell, daemon or process-tree ownership claimed. Environment is inherited from the reviewed existing dev session; verify effective profile, connection and external targets independently. Do not pass secrets in command arguments. If project needs daemons, multi-process tooling, container lifecycle or remote processes, use approved project-native controls and record exact ownership; unsupported managed launch is BLOCKED rather than force-kill.

Runtime review JSON: schema_version, contract_sha256 (canonical JSON of runtime_binding excluding review and review_sha256), decision, reviewer, provenance, evidence (separate run-local file), evidence_sha256, targets_reviewed, side_effects_reviewed. All approvals must come from actual independent review. External segment records have id, required_real, mode (sandbox/simulated/not_applicable). required_real requires sandbox plus evidence {job, artifact} naming a planned job artifact. The gate verifies captured nonempty artifact and successful job; review must establish actual sandbox interaction and result, not merely file existence.

## Launch / Doctor / Drive / Evidence / Cleanup

    python <skill>/scripts/runtime.py doctor --root . --run-id <id>

Read-only live identity probes; no startup, data mutation or acceptance. For already-running approved services, use the usual freeze/run/gate. For owned single foreground processes:

    python <skill>/scripts/runtime_session.py session --root . --run-id <id>

Requires complete reviewed design and plan, runtime contract and fresh run. Preflight before launch; refuse occupied ports. On Windows, query both IPv4/IPv6 system TCP listener tables through GetExtendedTcpTable; ambiguous connection timeout is never treated as an available port. Unknown listener-table state blocks. This is a preflight check, not an atomic port reservation. Write local pending marker, start direct Popen handles, capture raw logs, check actual HTTP challenge and expected PID, call unchanged strict freeze and planned jobs (with runtime checks before/after each). Native job failure is preserved, mandatory blocked execution stops further jobs. Session returns EXECUTED_REVIEW_REQUIRED, not PASS. It then terminates only live direct child handles it owns, waits, checks endpoint closure, records session/cleanup evidence. No PID-based kill, shared service shutdown, generic data deletion or guarantee that grandchildren stopped. Unknown state, partial startup, stale marker or uncertain endpoint closure blocks further acceptance; inspect manually, do not force-remove marker or kill a PID from a stale record. A crashed supervisor cannot recover its Popen handles; explicit reviewed recovery and project-native resource identification remain required. Keep logs local, sanitize separately before sharing.

    python <skill>/scripts/runtime_session.py cleanup-status --root . --run-id <id>

Reports recorded cleanup only. It cannot clean orphaned processes. After session, perform actual independent final evidence review and call original gate (or report.py gate). Gate checks current contract file identity, recorded challenge/identity per job, session ownership, cleanup record, captured logs and required sandbox artifacts; it does not reconnect stopped owned services. For externally managed services, the recorded before/after observations do not prove continuous identity. Reuse-check remains historical evidence only and checks static runtime contract. Existing real browser and native assertions remain required.

## Current boundary

Initial adapter and direct process supervisor only. Real test data lifecycle, generic Java/Vue/Spring build/DB adapter, remote and multi-process cleanup, continuous identity monitoring, operation-level knowledge verification, maintain and historical defect feedback remain to be implemented and evaluated. Synthetic fixture reviews and local HTTP tests do not prove real host independence, actual project target safety, or Token/detection improvements.


## Opt-in SQLite fixture ownership

See [fixture-data.md](fixture-data.md). Dedicated existing test tables only. The supervised session creates one reviewed uniquely owned row after live identity checks, verifies ownership before and after native jobs, then removes only its exact row after owned processes stop. Unknown ownership or changed data remains blocked. Gate rechecks absence and journal evidence. No generic business-table cleanup.

## Supplementary Java/Vue build evidence

    python <skill>/scripts/runtime_assets.py inspect --root .

Read-only conventional Maven/Gradle and Vue/Vite build candidates, JAR metadata and existing dist/assets digests; no automatic installation, build or launch. Inspect actual project commands and nonstandard outputs independently. Optional runtime_binding.build_checks rows: {id,kind,url,artifact,artifact_sha256}; kind=served_bytes compares actual loopback served JS/CSS/HTML bytes with reviewed local build artifact. kind=spring_git additionally needs git_commit, full current HEAD SHA matching actual JAR git.properties and the explicit loopback Spring info response git.commit.id (or id.full). Both types are bound in the runtime review and verified during live observation before/after native jobs. No credentials, automatic actuator enabling or production probes. Metadata alone does not prove the active process loaded that exact JAR, dirty-source rebuild, browser navigation or actual DB connection. This is supplementary evidence; original runtime identity, effective profile, actual API/DB and mandatory browser tests remain required. Unsupported adapters remain explicit limitations.

## Bounded diagnostic retries

See [diagnostic.md](diagnostic.md). Explicit reviewed new diagnostic runs only, maximum two per original attempt. Preserve original result and evidence, keep each run separate, and never issue PASS for diagnostic attempts.
