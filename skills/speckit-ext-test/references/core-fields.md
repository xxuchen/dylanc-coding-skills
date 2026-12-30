# Core workflow field guide

Read only the relevant role here. This index helps with syntax. Independently inspect the actual rules, changes, assertions, native evidence and applicable policies. The full project and Skill controls still apply. For Web, runtime, managed catalogs, special metrics or ambiguous policy open the corresponding reference. Never infer approval from structure.

## Design

Create one fresh .specify/verification/runs/<id> directory. Write two JSON objects there. No prior verdict, credentials or copied review. Read only the relevant example if a field is unclear.

* plan.base.json — target, baseline, environment, core_workflow=true, applicability, jobs, metrics, browser. Each job has id, argv (argument array), cwd, timeout and, if mapped, junit (unique direct XML filename). Include raw evidence in artifacts (unique direct filenames, different from junit). Commands run from project root by default and must write to that run. browser has required and reason or the real browser cases. Retain mandatory commands. Never guess applicability. Requirements, scenarios and regressions are derived at prepare. If no regressions, explain no_regressions_reason.
* metrics keys changed_line, changed_branch, core_mutation have minimum 90/85/80 or stronger. Only with genuine prior approval, quality_policy={review,sha256} binds an approval filename and its actual digest. That JSON has schema_version=1, decision=APPROVED, reviewer, provenance, target, baseline, exceptions (only lowered keys, each {default,minimum}), omissions (exact omitted keys to specific reasons), reason, evidence, evidence_sha256. Both files direct in run. Check actual authority, never manufacture it. See quality-gates.md.
* test-matrix.json — version=1, review={} until independent review, plus these arrays and documentation object:
  * sources: id, path, kind (spec/contract/history/existing-test/implementation/impact/exploration/policy), locator, candidate_count, no_candidates_reason when zero.
  * candidates: id, source_id, locator, title, action (keep/improve/replace/merge/exclude), reason, obligations=[{group,id}], case_ids. Exclusions need exclusion_reason. Keep links reused cases, improve/replace links modified or new. Count by source.
  * cases: id, job, case (exact unique JUnit classname::name), title, steps, expected, assertion, reason, origin (new/reused/modified), source_ids. Capture all applicable business outcomes with strong native assertions or outcome bindings. Preserve negative controls.
  * coverage: group (requirements/scenarios/regressions), id, case_ids, source_ids. Include every approved obligation and every final native case.
  * documentation: scope, test_data, impact, risks, applicability, tools, browser_mode, candidate_assessments=[{id,assessment,before_assertion,after_assertion}] for every candidate.
* Run design_docs.py check-draft on both files before review. It checks mappings, job/policy format and rendering in memory, never executes jobs. It cannot validate all fields or semantics.

## Independent pre-review

Inspect approved rules and raw diff independently before reading the draft. Recompute business expectations. Review environment, effects, actual tests, candidates, scope, metrics and mapping. Write review only for the actual decision with designer, reviewer, provenance, decision, open_blockers (integer), inventory_complete, business_expectations_valid, scope_complete, assertions_effective, dispositions_justified, executable, regression_complete, browser_scope_valid, independent_review. All checks true, zero open blockers and APPROVED required to proceed. Add documentation.review_scope and review_findings=[{finding,evidence,resolution}] in documentation. No bypass on unresolved findings.

## Independent final review

Check original native results and failures, actual business values including positive controls, scope, policy, hashes and cleanup. Use report.py log-index --root . --run-id <id> --job <job> for navigation. Write fresh review notes after execution. See assets/review.example.json for review.json fields. design_evidence and review_evidence reference distinct real files in the run. Final evidence cannot be one of the frozen design files. Account for every confirmed blocking defect, including failed cases. Use actual provenance, never copy a prior review. Only report.py finish issues the standard combined gate and report.
