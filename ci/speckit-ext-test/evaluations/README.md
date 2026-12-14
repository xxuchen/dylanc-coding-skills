# Agent benchmark infrastructure (v0.5.0 preparation)

Development only. The old Skill remains pinned to ad7790e5978661207e2986b7c0093c4012bac589. This directory captures inputs and checks normalized usage records; it does not invoke an Agent or create an independent hidden oracle. No real Token baseline exists yet. The aggregation prototype and its tests are copied unchanged from the stage-0 delivery. See [evaluation protocol](../../../docs/speckit-ext-test/v0.5.0/03_评测方案.md).

## Reproduce the mechanical checks

From the repository root, with Python 3.10+ and Git:

    python -m unittest discover -s ci/speckit-ext-test/evaluations -v
    python ci/speckit-ext-test/evaluations/score.py ci/speckit-ext-test/evaluations/sample_results.json

The sample is synthetic and cannot establish release readiness. The existing Skill CI and runtime fixtures remain mandatory.

## Capture a baseline

Use a separate fresh detached checkout of the pinned old Skill, a fresh isolated evaluation project at the preregistered commit, and a separate output/evidence directory. Capture before installing the Skill in an isolated host profile and running the actual Agent. The operator must prevent other Skills or shared memory influencing the run. Example PowerShell (supply real values in variables):

    git worktree add --detach $OldCheckout ad7790e5978661207e2986b7c0093c4012bac589
    python ci/speckit-ext-test/evaluations/baseline.py capture --arm old --skill-root $OldCheckout --project-root $ProjectCheckout --project-commit $ProjectCommit --host $HostName --host-version $HostVersion --model $Model --environment $EnvironmentId --case-id $CaseId --replicate 1 --task $TaskFile --output $Manifest

The capture command rejects dirty checkouts, hidden index flags, untracked and ignored inputs in the captured scope, and unsupported tracked symlinks/submodules. It records the commit and actual tracked-byte digest. It does not install the Skill or establish which runtime the host loads. The independent evaluator must verify the installed Skill bytes against the manifest, environment identity, allowed operations and isolated state. Keep outputs outside the captured checkouts; use explicit project fixture setup after capture. Candidate capture uses --arm new and --skill-commit with the frozen candidate commit.

## Token evidence

Normalize native host exports to a JSON ledger (the host-specific export and normalization must be reviewed; no guessed field mapping). Include schema_version=1, complete (boolean), review_ref, expected_call_ids (unique call IDs including child agents/retries) and events. Each event has call_id, session_id, input_tokens, output_tokens, raw_ref (relative file inside evidence directory), raw_sha256. Input/output counts must already include their respective cache/reasoning subcounts without double counting. If a host cannot provide complete usage, set complete=false and preserve evidence of that limitation. Keep raw logs local and sanitized according to project policy.

    python ci/speckit-ext-test/evaluations/baseline.py usage $UsageLedger --evidence-root $EvidenceDir --output $UsageSummary

The script checks IDs, file digests and arithmetic; a missing call or incomplete ledger yields tokens=null, invalid/duplicate evidence is rejected. It cannot prove native logs genuinely account for every invocation or that normalized numbers match source; an independent evaluator must check this. Record capture and usage references with the independent oracle and runtime evidence in the score input. No hidden truth, raw session exports, credentials or actual evaluation records belong in Git.

## Status

Phase 0 remains PARTIAL/BLOCKED until real old-version Agent measurements, representative frozen projects, independent hidden samples and audited usage are available. No Skill prompt or runtime quality gate has been changed by this preparatory commit.
