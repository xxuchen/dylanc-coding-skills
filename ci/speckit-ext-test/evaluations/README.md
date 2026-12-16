# Agent benchmark infrastructure (v0.5.0 preparation)

Development only. The old Skill remains pinned to ad7790e5978661207e2986b7c0093c4012bac589. This directory captures inputs and checks normalized usage records; it does not invoke an Agent or create an independent hidden oracle. No real Token baseline exists yet. The aggregation prototype has been extended in stage 5; its tests remain mechanical checks. See [evaluation protocol](../../../docs/speckit-ext-test/v0.5.0/03_评测方案.md).

## Reproduce the mechanical checks

From the repository root, with Python 3.10+ and Git:

    python -m unittest discover -s ci/speckit-ext-test/evaluations -v
    python ci/speckit-ext-test/evaluations/score.py ci/speckit-ext-test/evaluations/sample_results.json

The sample uses score-input schema v3 and is synthetic; it cannot establish release readiness. Every scored pair must carry the `capture_pair_id` and `capture_pair_ref` produced by the pairing check. The existing Skill CI and runtime fixtures remain mandatory.

## Capture a baseline

Use a separate fresh detached checkout of the pinned old Skill, a fresh isolated evaluation project at the preregistered commit, and a separate output/evidence directory. Capture before installing the Skill in an isolated host profile and running the actual Agent. The operator must prevent other Skills or shared memory influencing the run. Example PowerShell (supply real values in variables):

    git worktree add --detach $OldCheckout ad7790e5978661207e2986b7c0093c4012bac589
    python ci/speckit-ext-test/evaluations/baseline.py capture --arm old --skill-root $OldCheckout --project-root $ProjectCheckout --project-commit $ProjectCommit --host $HostName --host-version $HostVersion --model $Model --environment $EnvironmentId --case-id $CaseId --replicate 1 --task $TaskFile --output $Manifest

The capture command rejects dirty checkouts, hidden index flags, untracked and ignored inputs in the captured scope, and unsupported tracked symlinks/submodules. It records the commit and actual tracked-byte digest. It does not install the Skill or establish which runtime the host loads. Verify the copied installation against the frozen manifest before running:

    python ci/speckit-ext-test/evaluations/baseline.py verify-install --source-root $SkillCheckout --install-root $InstalledSkillDirectory --manifest $Manifest --output $InstallCheck

The verifier compares the complete installed file set and bytes with the clean captured Git checkout. It rejects missing/extra files, symlinks and byte drift. `MATCHED_NOT_HOST_LOAD_PROVEN` confirms only the supplied directory bytes; the evaluator must still confirm the host actually discovers and loads that exact path, plus environment identity, allowed operations and isolated state. Keep outputs outside the captured checkouts; use explicit project fixture setup after capture. Candidate capture uses --arm new and --skill-commit with the frozen candidate commit.


## Verify old/new captures are a matched pair

After creating one pre-run capture manifest for each arm, validate that the two
runs use the same project commit and tracked-content digest, task digest,
host/version, model, environment, case ID, and replicate. The old arm must be
the pinned commit and the new arm must be a distinct candidate.

    python ci/speckit-ext-test/evaluations/pairing.py --old $OldManifest --new $NewManifest --output $PairManifest

The output status is `MATCHED_CAPTURE_ONLY`. Copy its `pair_id` into the score row as `capture_pair_id`, and retain a resolvable `capture_pair_ref` to this pair manifest. The scorer rejects missing or duplicate pair IDs. For real score files, it also validates the pair-manifest file, SHA-256 and captured context under `--evidence-root`. It proves that the recorded
capture fields agree; it does not prove that the host loaded the recorded Skill,
that sessions/memory/cache/tools were isolated, or that the task and evidence
are authentic. Those checks remain the independent evaluator's responsibility.
The pair record never authorizes release. A mismatch exits nonzero and writes no
output. Run the pairing regression tests with the evaluation test suite.

## Score input schema v3

Each row must include unique `capture_pair_id`, relative `capture_pair_ref`, `capture_pair_sha256`, host version, project commit/content digest, and task digest. For real results, run the scorer with `--evidence-root $EvidenceDir`; it verifies the referenced manifest exists inside that root, matches its SHA-256, pinned old/new Skill identities and canonical pair fingerprint, and has the same host/model/environment/case/replicate/project/task context as the score row. Older schema-v1/v2 score files must be reviewed and migrated before use; do not silently treat them as v3.

For each real score row, use the exact pair-manifest file under the evidence root,
copy its `pair_id`, and record its SHA-256:

    (Get-FileHash $PairManifest -Algorithm SHA256).Hash.ToLower()

Then run:

    python ci/speckit-ext-test/evaluations/score.py $ActualResults --evidence-root $EvidenceDir

The scorer validates file containment, manifest digest, pinned old/new Skill identities, canonical pair fingerprint, pair ID, and captured host/model/environment/case/replicate/project/task context. It still cannot
prove that the host actually loaded the Skill or that hidden truth and usage
events were independently produced.

## Token evidence

Normalize native host exports to a JSON ledger (the host-specific export and normalization must be reviewed; no guessed field mapping). Include schema_version=1, complete (boolean), review_ref, expected_call_ids (unique call IDs including child agents/retries) and events. Each event has call_id, session_id, input_tokens, output_tokens, raw_ref (relative file inside evidence directory), raw_sha256. Input/output counts must already include their respective cache/reasoning subcounts without double counting. If a host cannot provide complete usage, set complete=false and preserve evidence of that limitation. Keep raw logs local and sanitized according to project policy.

    python ci/speckit-ext-test/evaluations/baseline.py usage $UsageLedger --evidence-root $EvidenceDir --output $UsageSummary

The script checks IDs, file digests and arithmetic; a missing call or incomplete ledger yields tokens=null, invalid/duplicate evidence is rejected. It cannot prove native logs genuinely account for every invocation or that normalized numbers match source; an independent evaluator must check this. Record capture and usage references with the independent oracle and runtime evidence in the score input. No hidden truth, raw session exports, credentials or actual evaluation records belong in Git.

## Status

Phase 0 remains PARTIAL/BLOCKED until real old-version Agent measurements, representative frozen projects, independent hidden samples and audited usage are available. No Skill prompt or runtime quality gate has been changed by this preparatory commit.

## Stage-5 measurement and lifecycle reporting

The existing scorer accepts optional paired row `sequence` (stable ID) and `step` (positive integer, starting with init at step 1), grouped by host/model/environment/replicate. Only a contiguous observed prefix with actual complete tokens and executed rows produces cumulative savings and an observed sustained break-even step; missing inputs remain null. This is descriptive, not a future forecast or evidence of full lifecycle completion. Keep complete actual manifests and review.

Each arm may also supply `resources` with `cpu_ms`, `peak_rss_bytes`, `asset_bytes` (nonnegative integer or null per field) and `evidence_ref`. Use comparable independent host/project measurements: total CPU time for the whole workload, peak aggregate working-set/RSS under the same measurement convention, and retained verification-asset bytes within the same declared scope. Capture actual raw measurements; do not infer from token counts. Score reports sums for CPU and maxima for peak RSS/asset bytes only if all rows for that metric are known, plus measured/total row counts. Raw CPU/RSS conventions, timing limits and approval remain external. For ablation, freeze one altered mechanism per candidate, run both matched arms with the same oracle and gates, and score the separate paired files; record exact patch/commit and causal interpretation. No generic production feature switches, fake measurements or automatic release decisions.

## Paired cluster uncertainty (stage 5)

An independent evaluator may add a nonempty `cluster_id` to each acceptance pair before running the experiment. Register clusters so all related tasks/replicates within a project or dependent task family are resampled together. Use the same cluster ID for each replicate of a case. Do not invent independent clusters after seeing the results. The scorer does not infer cluster independence from case IDs or verify preregistration.

Each host/model/environment stratum now reports `paired_cluster_uncertainty`: fixed-seed paired percentile bootstrap with 2,000 resamples, defect-bearing cluster count, marginal old/new miss-rate intervals, paired difference, ratio (only if every draw has a nonzero old-arm miss rate), and the target contrast new minus old/20. No pooled inference across strata. Missing cluster IDs, fewer than two defect-bearing clusters, or zero observed misses in either arm produce UNAVAILABLE; zero-event samples require an appropriate independent analysis rather than a degenerate interval. Results are exploratory, not a release criterion or a significance claim. Independent review of sample adequacy, actual dependency structure, preregistration and zero-event uncertainty remains required.


## Stage-0 development verification (2026-12-15)

The evaluation infrastructure currently contains 81 standard-library unit tests:

- `test_baseline.py`: 17 tests for pinned checkout capture and raw usage evidence normalization.
- `test_pairing.py`: 17 tests for old/new capture matching, deterministic pair identity and failure behavior.
- `test_score.py`: 47 tests for provenance validation, metric denominators, missing data, lifecycle costs and exploratory cluster uncertainty.

The initial 79-test suite passed on Ubuntu 24.04 and Windows, each with Python 3.10 and 3.12. Two additional negative tests now verify that claimed coverage without valid mandatory evidence or a required browser pass is excluded from effective coverage. The updated 81-test suite passed in the latest full CI. This is a development verification result only. It does not establish real Agent quality, independent hidden-oracle validity, actual host Token completeness, or release readiness.

Final full CI after the coverage correction: [run 49503178774](https://github.com/xxuchen/dylanc-coding-skills/actions/runs/49503178774). All six jobs passed. The 302 Skill tests and 81 evaluation tests passed in all four OS/Python combinations; both Windows and Ubuntu runtime fixture jobs passed.

## Host metering

Use a fresh private evidence directory **outside** the test project for each arm. Keep raw streams and stderr private. In the normal host shell, replace the model and paths with the frozen ones.

```powershell
python ci/speckit-ext-test/evaluations/meter.py capture --project $Project --task $TaskFile --output $PrivateArm --name designer --model $Model --sandbox workspace-write
python ci/speckit-ext-test/evaluations/meter.py collect --plan "$PrivateArm/plan.json" --output "$PrivateArm/usage.json"
```

Capture invokes Codex CLI directly, defaults to read-only and never changes authentication or approval policy. Every launch uses a new name. Keep interrupted launches and add each separately launched reviewer and retry. Register expected roles before starting. Example plan for a single CLI smoke, with the prompt SHA-256 and real review reference supplied by the evaluator:

```json
{"task_sha256":"<task SHA-256>","review_ref":"<review reference>",
 "attempts":[{"file":"designer.jsonl","receipt":"designer.receipt.json","format":"codex-exec"}]}
```

Every attempt is a separate JSONL file in that directory. Override task_sha256 on the individual attempt when the reviewer prompt differs. Set child_usage_disjoint to true only with verified non-overlapping parent and child metering. The collector writes baseline-compatible usage with hashes and reports the measured subtotal. Review completeness separately before using any number. Count all participants once, never mix a rollout and its CLI export. Missing or inconsistent usage means unknown total. Do not compare a subset of successful attempts.

- `codex-exec` consumes finished turns. Cached input and reasoning are subsets. An unresolved child or an unsuccessful turn prevents a complete measurement.
- `codex-session` accepts fresh session exports with task boundaries and matching cumulative and last-call token deltas. Repeated identical snapshots add nothing. Forks, missing deltas and unresolved child provenance require another source.
- `antigravity` accepts only per-generation records with a stable call_id or id and usage at the top level or inside message. Only use it after confirming input excludes cache reads and there is no separate cache-write cost. Supply session_id and an independently obtained, ordered expected_ids array.
- `chat-completions` consumes complete, non-streaming responses with prompt, completion and total counters. Supply session_id and ordered expected_ids.

The result cannot attest to unreported provider-side retries or host configuration. Archive protected raw evidence for scored comparisons. The opt-in live_smoke.py uses a local model on loopback and disposable public dispatch fixtures. It measures the reporting step and CLI transport only. Neither those results nor the fault injection development set qualify for the blind acceptance targets.

In the branch-only loopback workflow, both skills are installed against a fresh copy of the same tiny Python project. The tool never supplies model-service credentials. The test-only observer in local_usage.py accepts just the local fixture's Responses route and consumes server counters. It records no prompts or generated text. A partial provider subtotal and a completed CLI stream are two views of one run. Never add them. A successful transport job does not establish that the model invoked the skill or ran the business tests. The CLI attempts are explicitly NOT_SCORED.
