"""Disposable Git repository smoke tests; no application or network required."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from design_fixture import prepare_design

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "verify.py"


class GateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        for command in (["init", "-q"], ["config", "user.email", "test@example.invalid"],
                        ["config", "user.name", "Test"], ["commit", "--allow-empty", "-qm", "fixture"]):
            subprocess.run(["git", "-C", str(self.root), *command], check=True)
        self.run_dir = self.root / ".specify/verification/runs/test"
        self.run_dir.mkdir(parents=True)
        self.report = self.run_dir / "api.xml"
        self.xml = '<testsuite tests="1"><testcase classname="Demo" name="works"/></testsuite>'
        metric_data = {
            "changed_line": {"numerator": 90, "denominator": 100, "evidence": "line.json"},
            "changed_branch": {"numerator": 85, "denominator": 100, "evidence": "branch.json"},
            "core_mutation": {"numerator": 80, "denominator": 100, "evidence": "mutation.json"},
        }
        writes = [
            (self.report, self.xml),
            (self.run_dir / "line.json", '{"fixture":"changed-line"}'),
            (self.run_dir / "branch.json", '{"fixture":"changed-branch"}'),
            (self.run_dir / "mutation.json", '{"fixture":"core-mutation"}'),
            (self.run_dir / "coverage.xml", "<coverage lines='100'/>"),
            (self.run_dir / "metrics.json", json.dumps(metric_data)),
        ]
        code = "from pathlib import Path; " + "; ".join(
            "Path(" + repr(str(path)) + ").write_text(" + repr(value) + ", encoding='utf-8')"
            for path, value in writes)
        self.job = {"id": "api", "cwd": ".", "timeout": 10, "junit": "api.xml",
                    "artifacts": ["line.json", "branch.json", "mutation.json", "coverage.xml"],
                    "argv": [sys.executable, "-c", code]}
        self.ref = [{"job": "api", "case": "Demo::works"}]
        self.plan = {"target": "fixture", "baseline": "fixture", "environment": "isolated",
                     "core_workflow": True,
                     "requirements": {"FR": self.ref}, "scenarios": {"SC": self.ref},
                     "regressions": {"REG": self.ref}, "jobs": [self.job],
                     "metrics": {name: {"minimum": floor} for name, floor in
                                 (("changed_line", 90), ("changed_branch", 85), ("core_mutation", 80))},
                     "browser": {"required": False, "reason": "synthetic non-Web unit fixture"}}
        self.review = dict.fromkeys(("independent_design", "independent_review", "scope_complete",
                                     "assertions_valid", "environment_safe", "applicability_valid",
                                     "metrics_valid", "source_approved"), True)
        self.review.update(blocking_defects=0, high_security_defects=0,
                           design_evidence="design.md", review_evidence="review.md",
                           reviewer="fixture-final-reviewer", provenance="SYNTHETIC separate post-execution review fixture")
        for file in ("design.md", "review.md"):
            (self.run_dir / file).write_text("synthetic fixture only", encoding="utf-8")
        self.put("review.json", self.review)
        (self.root / "spec.md").write_text("Synthetic requirement fixture", encoding="utf-8")

    def put(self, name, value):
        (self.run_dir / name).write_text(json.dumps(value), encoding="utf-8")

    def call(self, action, *extra):
        return subprocess.run([sys.executable, str(SCRIPT), action, "--root", str(self.root),
                               "--run-id", "test", *extra], capture_output=True, text=True)

    def freeze(self):
        self.put("plan.json", self.plan)
        prepare_design(self.root, self.run_dir, self.plan, "spec.md")
        p = self.call("freeze")
        self.assertEqual(p.returncode, 0, p.stderr)

    def run_job(self):
        p = self.call("run", "--job", "api")
        self.assertEqual(p.returncode, 0, p.stderr)

    def gate(self, status, code):
        p = self.call("gate")
        self.assertEqual(p.returncode, code, p.stderr + p.stdout)
        self.assertEqual(json.loads((self.run_dir / "gate.json").read_text())["status"], status)

    def test_pass(self):
        self.freeze()
        self.run_job()
        self.gate("PASS", 0)


    def commit_sources(self):
        subprocess.run(["git", "-C", str(self.root), "add", "--", ".gitignore", "spec.md"], check=True)
        subprocess.run(["git", "-C", str(self.root), "commit", "-qm", "fixture sources"], check=True)

    def reuse_fixture(self, commit=True):
        (self.root / ".gitignore").write_text(".specify/verification/runs/\n", encoding="utf-8")
        self.freeze()
        self.run_job()
        self.gate("PASS", 0)
        if commit:
            self.commit_sources()

    def test_gate_json_on_non_utf8_console_preserves_unicode(self):
        self.plan["target"]="报价功能"
        self.freeze()
        self.run_job()
        env=dict(os.environ,PYTHONIOENCODING="cp1252")
        p=subprocess.run([sys.executable,str(SCRIPT),"gate","--root",str(self.root),"--run-id","test"],
                         capture_output=True,env=env)
        self.assertEqual(p.returncode,0,p.stderr)
        self.assertEqual(json.loads(p.stdout)["target"],"报价功能")

    def test_legacy_frozen_plan_is_read_only_reuse_only(self):
        self.reuse_fixture()
        plan = json.loads((self.run_dir / "plan.json").read_text())
        plan.pop("core_workflow")
        self.put("plan.json", plan)
        seal = json.loads((self.run_dir / "freeze.json").read_text())
        seal.pop("workflow_mode", None)
        seal["plan_sha256"] = hashlib.sha256((self.run_dir / "plan.json").read_bytes()).hexdigest()
        self.put("freeze.json", seal)

        # Model a genuinely pre-upgrade frozen run: its original gate was
        # produced from this exact legacy plan and therefore carries its hash.
        # Legacy job records also bind the legacy plan digest. Re-seal the
        # synthetic historical record and update the gate's evidence hash.
        record_path = self.run_dir / "api.result.json"
        record = json.loads(record_path.read_text(encoding="utf-8"))
        record["plan_sha256"] = seal["plan_sha256"]
        record_path.write_text(json.dumps(record), encoding="utf-8")

        original_gate_data = json.loads((self.run_dir / "gate.json").read_text(encoding="utf-8"))
        original_gate_data["plan_sha256"] = seal["plan_sha256"]
        original_gate_data["input_hashes"]["api.result.json"] = hashlib.sha256(record_path.read_bytes()).hexdigest()
        self.put("gate.json", original_gate_data)
        original_gate = (self.run_dir / "gate.json").read_bytes()
        reuse = self.call("reuse-check")
        self.assertEqual(reuse.returncode, 0, reuse.stderr)
        self.assertEqual(json.loads(reuse.stdout)["status"], "REUSE_CANDIDATE")
        self.assertEqual((self.run_dir / "gate.json").read_bytes(), original_gate)

        run = self.call("run")
        self.assertEqual(run.returncode, 2, run.stdout + run.stderr)
        self.assertIn("read-only reuse candidates", run.stderr)
        gate = self.call("gate")
        self.assertEqual(gate.returncode, 2, gate.stdout + gate.stderr)
        self.assertIn("read-only reuse candidates", gate.stderr)

    def test_reuse_after_commit_same_content(self):
        self.reuse_fixture()
        original = (self.run_dir / "gate.json").read_bytes()
        p = self.call("reuse-check")
        self.assertEqual(p.returncode, 0, p.stderr)
        result = json.loads(p.stdout)
        self.assertEqual(result["status"], "REUSE_CANDIDATE")
        self.assertNotEqual(result["current_commit"], result["original_snapshot"]["head"])
        self.assertEqual((self.run_dir / "gate.json").read_bytes(), original)
        self.assertEqual(self.call("gate").returncode, 2)  # original strict run is still immutable/stale

    def test_reuse_after_empty_commit(self):
        self.reuse_fixture()
        subprocess.run(["git", "-C", str(self.root), "commit", "--allow-empty", "-qm", "same tree"], check=True)
        self.assertEqual(self.call("reuse-check").returncode, 0)

    def test_reuse_rejects_changed_content(self):
        self.reuse_fixture()
        (self.root / "spec.md").write_text("different requirement")
        subprocess.run(["git", "-C", str(self.root), "commit", "-qam", "change"], check=True)
        self.assertEqual(self.call("reuse-check").returncode, 2)

    def test_reuse_rejects_dirty_worktree(self):
        self.reuse_fixture()
        (self.root / "untracked.txt").write_text("extra")
        self.assertEqual(self.call("reuse-check").returncode, 2)

    def test_reuse_rejects_tampered_artifact(self):
        self.reuse_fixture()
        self.report.write_text(self.xml + "\n")
        self.assertEqual(self.call("reuse-check").returncode, 2)

    def test_reuse_rejects_tampered_gate(self):
        self.reuse_fixture()
        data = json.loads((self.run_dir / "gate.json").read_text())
        data["counts"]["jobs"]["passed"] = 99
        self.put("gate.json", data)
        self.assertEqual(self.call("reuse-check").returncode, 2)

    def test_reuse_rejects_legacy_evidence(self):
        self.reuse_fixture()
        data = json.loads((self.run_dir / "freeze.json").read_text())
        data.pop("reuse_content")
        self.put("freeze.json", data)
        self.assertEqual(self.call("reuse-check").returncode, 2)

    def test_reuse_rejects_hidden_index_flags(self):
        self.reuse_fixture()
        for flag, undo in (("--assume-unchanged", "--no-assume-unchanged"), ("--skip-worktree", "--no-skip-worktree")):
            subprocess.run(["git", "-C", str(self.root), "update-index", flag, "spec.md"], check=True)
            self.assertEqual(self.call("reuse-check").returncode, 2)
            subprocess.run(["git", "-C", str(self.root), "update-index", undo, "spec.md"], check=True)

    def test_reuse_rejects_failed_gate(self):
        (self.root / ".gitignore").write_text(".specify/verification/runs/\n", encoding="utf-8")
        self.freeze()
        self.gate("BLOCKED", 2)
        self.commit_sources()
        self.assertEqual(self.call("reuse-check").returncode, 2)

    def test_browser_required_for_web_project(self):
        (self.root / "App.vue").write_text("<template>fixture</template>")
        self.put("plan.json", self.plan)
        p = self.call("freeze")
        self.assertEqual(p.returncode, 2)
        self.assertIn("Web project requires browser", p.stderr)

    def test_browser_applicability_cannot_be_omitted(self):
        self.plan.pop("browser")
        self.put("plan.json", self.plan)
        self.assertEqual(self.call("freeze").returncode, 2)

    def test_missing_browser_jobs(self):
        self.plan["browser"] = {"required": True, "base_url": "http://localhost:8000", "cases": []}
        self.put("plan.json", self.plan)
        self.assertEqual(self.call("freeze").returncode, 2)

    def test_missing_design_blocks_freeze(self):
        self.put("plan.json", self.plan)
        p = self.call("freeze")
        self.assertEqual(p.returncode, 2)
        self.assertIn("test plan review", p.stderr)

    def invalid_design(self, mutate, expected):
        self.put("plan.json", self.plan)
        matrix = prepare_design(self.root, self.run_dir, self.plan, "spec.md")
        mutate(matrix)
        self.put("test-matrix.json", matrix)
        p = self.call("freeze")
        self.assertEqual(p.returncode, 2, p.stderr)
        self.assertIn(expected, p.stderr)
        self.assertFalse((self.run_dir / "freeze.json").exists())

    def test_missing_candidate(self):
        self.invalid_design(lambda m: m["candidates"].clear(), "candidate inventory count mismatch")

    def test_exclusion_drops_coverage(self):
        def mutate(m):
            m["candidates"][0].update(action="exclude", exclusion_reason="invalid", case_ids=[])
        self.invalid_design(mutate, "drops required coverage")

    def test_unresolved_candidate(self):
        self.invalid_design(lambda m: m["candidates"][0].update(action="unresolved"), "unresolved candidate")

    def test_missing_requirement_coverage(self):
        self.invalid_design(lambda m: m["coverage"].pop(0), "omitted requirement")

    def test_invalid_expectation_review(self):
        self.invalid_design(lambda m: m["review"].update(business_expectations_valid=False), "business_expectations_valid")

    def test_same_reviewer(self):
        self.invalid_design(lambda m: m["review"].update(reviewer="fixture-designer"), "separate reviewer")

    def test_same_reviewer_case_and_whitespace_variant(self):
        self.invalid_design(lambda m: m["review"].update(reviewer="  FIXTURE-DESIGNER  "),
                            "separate reviewer")

    def test_design_drift_blocks_execution(self):
        self.freeze()
        (self.run_dir / "test-plan.md").write_text("changed after freeze")
        self.assertEqual(self.call("run", "--job", "api").returncode, 2)

    def test_design_drift_blocks_gate(self):
        self.freeze()
        self.run_job()
        (self.run_dir / "test-case-review.md").write_text("changed after execution")
        self.assertEqual(self.call("gate").returncode, 2)

    def test_approved_keep_merge_and_exclude(self):
        self.put("plan.json", self.plan)
        matrix = prepare_design(self.root, self.run_dir, self.plan, "spec.md")
        case = matrix["cases"][0]
        case["origin"] = "reused"
        candidate = matrix["candidates"][0]
        candidate["action"] = "keep"
        duplicate = dict(candidate, id="C2", action="merge", reason="duplicate scenario")
        excluded = dict(candidate, id="C3", action="exclude", exclusion_reason="out-of-scope",
                        obligations=[], case_ids=[], reason="unrelated legacy test")
        matrix["candidates"].extend([duplicate, excluded])
        matrix["sources"][0]["candidate_count"] = 3
        self.put("test-matrix.json", matrix)
        p = self.call("freeze")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.run_job()
        self.gate("PASS", 0)
        result = json.loads((self.run_dir / "gate.json").read_text())
        self.assertEqual(result["test_design"]["actions"]["exclude"], 1)
        self.assertEqual(result["test_design"]["origins"]["reused"], 1)

    def test_new_cases_without_existing_candidates(self):
        self.put("plan.json", self.plan)
        matrix = prepare_design(self.root, self.run_dir, self.plan, "spec.md")
        matrix["candidates"] = []
        matrix["sources"][0].update(candidate_count=0, no_candidates_reason="no generated tests")
        self.put("test-matrix.json", matrix)
        self.assertEqual(self.call("freeze").returncode, 0)
        self.run_job()
        self.gate("PASS", 0)

    def test_ignored_source_drift(self):
        (self.root / ".gitignore").write_text("spec.md\n", encoding="utf-8")
        self.freeze()
        (self.root / "spec.md").write_text("changed ignored source", encoding="utf-8")
        p = self.call("run", "--job", "api")
        self.assertEqual(p.returncode, 2)
        self.assertIn("reviewed source changed", p.stderr)

    def test_missing_job(self):
        self.freeze()
        self.gate("BLOCKED", 2)

    def test_missing_mapping_case(self):
        self.plan["requirements"] = {"FR": [{"job": "api", "case": "Demo::missing"}]}
        self.freeze()
        self.run_job()
        self.gate("BLOCKED", 2)

    def test_native_failure_even_with_zero_exit(self):
        self.job["argv"][-1] = self.job["argv"][-1].replace("/></testsuite>", "><failure/></testcase></testsuite>")
        self.freeze()
        self.run_job()
        self.gate("FAIL", 1)

    def test_skipped(self):
        self.job["argv"][-1] = self.job["argv"][-1].replace("/></testsuite>", "><skipped/></testcase></testsuite>")
        self.freeze()
        self.run_job()
        self.gate("BLOCKED", 2)

    def test_tampered_report(self):
        self.freeze()
        self.run_job()
        self.report.write_text(self.xml + "\n")
        self.gate("BLOCKED", 2)

    def test_source_drift(self):
        self.freeze()
        (self.root / "new-source.txt").write_text("changed")
        self.assertEqual(self.call("run", "--job", "api").returncode, 2)

    def test_stale_report(self):
        self.freeze()
        self.report.write_text(self.xml)
        self.assertEqual(self.call("run", "--job", "api").returncode, 2)

    def test_review_missing_independence(self):
        self.review["independent_review"] = False
        self.put("review.json", self.review)
        self.freeze()
        self.run_job()
        self.gate("BLOCKED", 2)

    def test_final_reviewer_must_differ_from_designer(self):
        self.freeze()
        self.run_job()
        self.review["reviewer"] = "  FIXTURE-DESIGNER "
        self.put("review.json", self.review)
        self.gate("BLOCKED", 2)
        data = json.loads((self.run_dir / "gate.json").read_text())
        self.assertTrue(any("distinct from test designer" in x for x in data["blocked"]))

    def test_final_review_requires_reviewer_and_provenance(self):
        self.freeze()
        self.run_job()
        self.review.pop("provenance")
        self.put("review.json", self.review)
        self.gate("BLOCKED", 2)
        data = json.loads((self.run_dir / "gate.json").read_text())
        self.assertTrue(any("identity and session provenance" in x for x in data["blocked"]))

    def test_final_review_cannot_reuse_pre_execution_review_artifact(self):
        self.freeze()
        self.run_job()
        self.review["review_evidence"] = "test-plan-review.md"
        self.put("review.json", self.review)
        self.gate("BLOCKED", 2)
        data = json.loads((self.run_dir / "gate.json").read_text())
        self.assertTrue(any("cannot reuse a pre-execution design artifact" in x for x in data["blocked"]))

    def test_final_review_evidence_path_alias_cannot_reuse_design_evidence(self):
        self.freeze()
        self.run_job()
        self.review["review_evidence"] = "./design.md"
        self.put("review.json", self.review)
        self.gate("BLOCKED", 2)
        data = json.loads((self.run_dir / "gate.json").read_text())
        self.assertTrue(any("design and review evidence must be separate" in x for x in data["blocked"]))

    def test_metric_not_captured(self):
        self.freeze()
        self.run_job()
        (self.run_dir / "unrecorded.xml").write_text("unrecorded fixture")
        self.put("metrics.json", {
            "changed_line": {"numerator": 90, "denominator": 100, "evidence": "unrecorded.xml"},
            "changed_branch": {"numerator": 85, "denominator": 100, "evidence": "branch.json"},
            "core_mutation": {"numerator": 80, "denominator": 100, "evidence": "mutation.json"},
        })
        self.gate("BLOCKED", 2)

    def test_metric_threshold(self):
        self.freeze()
        self.run_job()
        self.put("metrics.json", {
            "changed_line": {"numerator": 8, "denominator": 10, "evidence": "coverage.xml"},
            "changed_branch": {"numerator": 85, "denominator": 100, "evidence": "branch.json"},
            "core_mutation": {"numerator": 80, "denominator": 100, "evidence": "mutation.json"},
        })
        self.gate("FAIL", 1)


if __name__ == "__main__":
    unittest.main()
