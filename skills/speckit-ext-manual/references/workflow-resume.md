# Correlated workflow checkpoints and recovery

Initialize the manual configuration first. A workflow records the Agent's reviewed execution; it does not replace impact analysis, actual browser/native verification, independent review, or the export gate.

Use a unique ID and a reviewed plan JSON with reviewed=true and target identifying the exact business scope. Start:

    python <skill>/scripts/workflow_run.py --run-id <id> start --plan <plan.json>

The stage order is impact → prepare → capture → generation → verification → export → render-review. For each stage:

    python <skill>/scripts/workflow_run.py --run-id <id> begin --stage impact --detail <detail.json>
    python <skill>/scripts/workflow_run.py --run-id <id> done --stage impact --detail <reviewed-output.json>

For a first begin, detail can be {}. A done detail must contain reviewed=true and artifacts, a nonempty array of project-relative existing output files. Preserve immutable reports, evidence and output manifests. For completed export outputs, record a manifest of actual output files and hashes and retain the export journal. For an inapplicable stage, review its applicability and create an explicit rationale artifact; do not invent results. A SKIPPED user-impact decision can stop the run rather than create delivery. Checkpoints track review and file integrity, not substantive semantic truth.

Set SPECKIT_MANUAL_RUN_ID to the same ID in the environment for each actual helper command invoked during a running stage (PowerShell: $env:SPECKIT_MANUAL_RUN_ID = '<id>'; POSIX shells: export SPECKIT_MANUAL_RUN_ID='<id>'). Core command logs then include the workflow ID and active stage. Do not set this variable before starting a stage. Remove it after the run (PowerShell Remove-Item Env:SPECKIT_MANUAL_RUN_ID; POSIX unset SPECKIT_MANUAL_RUN_ID).

On interruption inspect:

    python <skill>/scripts/workflow_run.py --run-id <id> status

Record an actual failure using fail --stage <stage> --detail <file> (error_type only, no secret-bearing error message). Resume the same stage with begin and retry_reviewed=true. For prepare/capture also require side_effects_reconciled=true after inspecting the current development environment and previous operations; never blindly replay side-effecting actions. Use a fresh capture ID for actual re-execution, preserve prior evidence. Chapter and format retries use their existing batch checkpoints. All earlier stage artifacts, business snapshot and configuration must match; otherwise start a new reviewed run. Inspect stale workflow locks before manual recovery.

Internal records: .specify/manual/workflow-runs/<id>/journal.json and .specify/manual/execution/<id>/*.json. Do not include them in customer delivery. CHECKPOINTS_COMPLETE_PENDING_HANDOFF_REVIEW only means checkpoints recorded. Require actual chapter PASS, valid test binding where applicable, final output review and project policy before handoff. This mechanism is Agent-driven, not automatic replay or automatic invocation of speckit-ext-test.
