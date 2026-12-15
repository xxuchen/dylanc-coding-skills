"""Stage-1 projection tests. Synthetic fixtures exercise mechanics only."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import design_docs
import report
import verify
from design_fixture import prepare_design, approve_fixture_quality


class OutputTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        for argv in (["init","-q"],["config","user.email","fixture@example.invalid"],
                     ["config","user.name","Fixture"],["commit","--allow-empty","-qm","fixture"]):
            subprocess.run(["git","-C",str(self.root),*argv],check=True,capture_output=True)
        self.run = self.root / verify.RUNS / "stage1"
        self.run.mkdir(parents=True)
        (self.root / "spec.md").write_text("Synthetic requirement",encoding="utf-8")
        self.xml = self.run / "api.xml"
        self.xml_text = '<testsuite tests="1"><testcase classname="Demo" name="works"/></testsuite>'
        refs=[{"job":"api","case":"Demo::works"}]
        self.plan={"target":"fixture","baseline":"fixture","environment":"isolated synthetic",
                   "core_workflow":True,
                   "requirements":{"R":refs},"scenarios":{"S":refs},"regressions":{"G":refs},
                   "jobs":[{"id":"api","cwd":".","timeout":30,"junit":"api.xml",
                            "argv":[sys.executable,"-c","from pathlib import Path; Path("+repr(str(self.xml))+").write_text("+repr(self.xml_text)+", encoding='utf-8'); print('fixture log')"]}],
                   "metrics":{},"browser":{"required":False,"reason":"synthetic non-Web"}}
        approve_fixture_quality(self.run,self.plan)
        self.data=prepare_design(self.root,self.run,self.plan,"spec.md")
        self.data["documentation"]={k:"synthetic "+k for k in (
            "scope","test_data","impact","risks","applicability","tools","browser_mode","review_scope")}
        self.data["documentation"]["candidate_assessments"]=[
            {"id":"C1","assessment":"synthetic review","before_assertion":"weak","after_assertion":"strong"}]
        self.data["documentation"]["review_findings"]=[
            {"finding":"weak assertion","evidence":"synthetic fixture","resolution":"replaced"}]
        self.put("plan.json",self.plan)
        self.put("test-matrix.json",self.data)
        for name in ("test-case-review.md","test-plan.md","test-plan-review.md"):
            (self.run/name).unlink()
        review=dict.fromkeys(verify.CHECKS,True)
        review.update(blocking_defects=0,high_security_defects=0,design_evidence="design.md",review_evidence="review.md")
        self.put("review.json",review)
        for name in ("design.md","review.md"):
            (self.run/name).write_text("Synthetic only",encoding="utf-8")

    def put(self,name,value):
        (self.run/name).write_text(json.dumps(value),encoding="utf-8")

    def call(self,script,action,*extra):
        return subprocess.run([sys.executable,str(Path(verify.__file__).parent/script),action,
                               "--root",str(self.root),"--run-id","stage1",*extra],
                              capture_output=True,text=True,encoding="utf-8",env=__import__("os").environ|{"PYTHONIOENCODING":"utf-8"})

    def materialize(self):
        p=self.call("design_docs.py","materialize")
        self.assertEqual(p.returncode,0,p.stderr)
        return p

    def final_review(self):
        # Synthetic post-execution evidence for gate mechanics only.
        (self.run/"final-review.md").write_text(
            "SYNTHETIC post-execution review fixture; no real independent reviewer claim.",
            encoding="utf-8")
        review=json.loads((self.run/"review.json").read_text(encoding="utf-8"))
        review.update(reviewer="fixture-final-reviewer",
                      provenance="SYNTHETIC post-execution CI fixture only",
                      review_evidence="final-review.md")
        self.put("review.json",review)

    def finish(self, run_job=True):
        self.materialize()
        self.assertEqual(self.call("verify.py","freeze").returncode,0)
        if run_job:
            p=self.call("verify.py","run","--job","api")
            self.assertEqual(p.returncode,0,p.stderr)
            self.final_review()
        return self.call("verify.py","gate")

    def test_mappings_match(self):
        self.assertEqual(design_docs.derive_mappings(self.data)["requirements"],self.plan["requirements"])

    def test_duplicate_native_mapping_rejected(self):
        self.data["cases"].append(dict(self.data["cases"][0],id="duplicate"))
        with self.assertRaises(ValueError): design_docs.derive_mappings(self.data)

    def test_preview_pending_never_writes(self):
        self.data["review"]["decision"]="PENDING"
        self.put("test-matrix.json",self.data)
        p=self.call("design_docs.py","preview")
        self.assertEqual(p.returncode,0,p.stderr)
        self.assertFalse((self.run/"test-plan.md").exists())
        self.assertNotIn("APPROVED",p.stdout)
        self.assertEqual(self.call("design_docs.py","materialize").returncode,2)

    def test_inconsistent_mapping_rejected(self):
        self.plan["requirements"]["R"][0]["case"]="Demo::wrong"
        self.put("plan.json",self.plan)
        self.assertEqual(self.call("design_docs.py","materialize").returncode,2)
        self.assertFalse((self.run/"test-plan.md").exists())

    def test_missing_findings_rejected(self):
        self.data["documentation"]["review_findings"]=[]
        self.put("test-matrix.json",self.data)
        self.assertEqual(self.call("design_docs.py","materialize").returncode,2)

    def test_missing_candidate_assessment_rejected(self):
        self.data["documentation"]["candidate_assessments"]=[]
        self.put("test-matrix.json",self.data)
        self.assertEqual(self.call("design_docs.py","materialize").returncode,2)

    def test_bad_review_rolls_back_generated_files(self):
        self.data["review"]["independent_review"]=False
        self.put("test-matrix.json",self.data)
        self.assertEqual(self.call("design_docs.py","materialize").returncode,2)
        self.assertFalse((self.run/"test-plan.md").exists())

    def test_existing_document_never_overwritten(self):
        p=self.run/"test-plan.md"
        p.write_text("manual",encoding="utf-8")
        self.assertEqual(self.call("design_docs.py","materialize").returncode,2)
        self.assertEqual(p.read_text(encoding="utf-8"),"manual")

    def test_materialize_preserves_matrix_and_freeze(self):
        original=(self.run/"test-matrix.json").read_bytes()
        self.materialize()
        self.assertEqual((self.run/"test-matrix.json").read_bytes(),original)
        self.assertFalse((self.run/"freeze.json").exists())
        self.assertEqual(self.call("verify.py","freeze").returncode,0)
        self.assertEqual(self.call("design_docs.py","materialize").returncode,2)

    def test_prepare_materializes_reviewed_design_only(self):
        result=self.call("report.py","prepare")
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(json.loads(result.stdout)["status"],"READY_FOR_USER_PLAN_REVIEW")
        self.assertTrue((self.run/"test-plan.md").exists())
        self.assertFalse((self.run/"freeze.json").exists())
        self.assertFalse(self.xml.exists())
        original=(self.run/"test-plan.md").read_bytes()
        self.assertEqual(self.call("report.py","prepare").returncode,0)
        self.assertEqual((self.run/"test-plan.md").read_bytes(),original)

    def test_prepare_does_not_approve_pending_review(self):
        self.data["review"]["decision"]="PENDING"
        self.put("test-matrix.json",self.data)
        self.assertEqual(self.call("report.py","prepare").returncode,2)
        self.assertFalse((self.run/"test-plan.md").exists())
        self.assertFalse((self.run/"freeze.json").exists())

    def test_execute_native_plan_stops_before_final_gate(self):
        self.materialize()
        result=self.call("report.py","execute")
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(json.loads(result.stdout)["status"],"EXECUTED_REVIEW_REQUIRED")
        self.assertTrue((self.run/"api.result.json").exists())
        self.assertFalse((self.run/"gate.json").exists())
        self.assertEqual(self.call("report.py","execute").returncode,2)
        self.final_review()
        self.assertEqual(self.call("report.py","gate").returncode,0)

    def test_execute_retains_failure_and_runs_other_mandatory_job(self):
        self.plan["jobs"][0]["argv"][-1]+="; raise SystemExit(1)"
        self.plan["jobs"].append({"id":"second","cwd":".","timeout":30,
                                 "argv":[sys.executable,"-c","print('second job')"]})
        self.put("plan.json",self.plan)
        self.materialize()
        result=self.call("report.py","execute")
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(json.loads(result.stdout)["job_exit_codes"],{"api":1,"second":0})
        self.assertFalse((self.run/"gate.json").exists())
        self.assertEqual(self.call("report.py","gate").returncode,1)

    def test_execute_rejects_unreviewed_design_before_start(self):
        self.data["review"]["independent_review"]=False
        self.put("test-matrix.json",self.data)
        self.assertEqual(self.call("report.py","execute").returncode,2)
        self.assertFalse(self.xml.exists())
        self.assertFalse((self.run/"freeze.json").exists())

    def test_compact_gate_invokes_original_and_preserves_result(self):
        self.materialize()
        self.assertEqual(self.call("verify.py","freeze").returncode,0)
        self.assertEqual(self.call("verify.py","run","--job","api").returncode,0)
        self.final_review()
        p=self.call("report.py","gate")
        self.assertEqual(p.returncode,0,p.stderr)
        d=json.loads(p.stdout)
        self.assertEqual(d["status"],"PASS")
        self.assertEqual(d["gate_exit_code"],0)
        raw=(self.run/"gate.json").read_bytes()
        self.assertEqual(json.loads((self.run/"gate-command.log").read_text(encoding="utf-8"))["status"],"PASS")
        self.assertEqual(self.call("report.py","gate").returncode,2)
        self.assertEqual((self.run/"gate.json").read_bytes(),raw)

    def test_compact_gate_blocked_exit(self):
        self.materialize()
        self.assertEqual(self.call("verify.py","freeze").returncode,0)
        p=self.call("report.py","gate")
        self.assertEqual(p.returncode,2,p.stderr)
        self.assertEqual(json.loads(p.stdout)["status"],"BLOCKED")

    def test_compact_gate_missing_frozen_record(self):
        p=self.call("report.py","gate")
        self.assertEqual(p.returncode,2,p.stderr)
        self.assertEqual(json.loads(p.stdout)["status"],"BLOCKED")
        self.assertFalse((self.run/"gate.json").exists())
        self.assertTrue((self.run/"gate-command.log").is_file())

    def test_gate_projection_and_no_overwrite(self):
        p=self.finish()
        self.assertEqual(p.returncode,0,p.stderr)
        original=(self.run/"gate.json").read_bytes()
        p=self.call("report.py","render")
        self.assertEqual(p.returncode,0,p.stderr)
        r=json.loads(p.stdout)
        self.assertEqual(r["status"],"PASS")
        self.assertEqual(r["counts"],json.loads(original)["counts"])
        self.assertIn("Demo", (self.run/"report.generated.md").read_text(encoding="utf-8"))
        self.assertEqual((self.run/"gate.json").read_bytes(),original)
        self.assertEqual(self.call("report.py","render").returncode,2)
        self.assertEqual(self.call("report.py","summary").returncode,0)

    def test_blocked_projection_is_blocked(self):
        p=self.finish(run_job=False)
        self.assertEqual(p.returncode,2)
        p=self.call("report.py","render")
        self.assertEqual(p.returncode,2,p.stderr)
        self.assertEqual(json.loads(p.stdout)["status"],"BLOCKED")
        self.assertIn("BLOCKED", (self.run/"report.generated.md").read_text(encoding="utf-8"))

    def test_fail_projection_is_fail(self):
        xml='<testsuite tests="1" failures="1"><testcase classname="Demo" name="works"><failure>synthetic failure</failure></testcase></testsuite>'
        self.plan["jobs"][0]["argv"]=[sys.executable,"-c","from pathlib import Path; Path("+repr(str(self.xml))+").write_text("+repr(xml)+", encoding='utf-8')"]
        self.put("plan.json",self.plan)
        p=self.finish()
        self.assertEqual(p.returncode,1)
        p=self.call("report.py","render")
        self.assertEqual(p.returncode,1,p.stderr)
        self.assertEqual(json.loads(p.stdout)["status"],"FAIL")

    def test_tampered_artifact_blocks_projection(self):
        self.assertEqual(self.finish().returncode,0)
        self.xml.write_text(self.xml_text+" ",encoding="utf-8")
        self.assertEqual(self.call("report.py","summary").returncode,2)

    def test_tampered_gate_blocks_projection(self):
        self.assertEqual(self.finish().returncode,0)
        gate=verify.read(self.run/"gate.json")
        gate["counts"]["jobs"]["passed"]=99
        self.put("gate.json",gate)
        self.assertEqual(self.call("report.py","summary").returncode,2)

    def test_stale_source_blocks_projection(self):
        self.assertEqual(self.finish().returncode,0)
        (self.root/"spec.md").write_text("changed",encoding="utf-8")
        self.assertEqual(self.call("report.py","summary").returncode,2)

    def test_log_index_bounded_no_raw_secret(self):
        log=self.run/"api.log"
        log.write_bytes(b"normal secret-token\n"+b"ERROR credential=secret-token\n"*55+b"x"*70000+b" exception\n")
        p=self.call("report.py","log-index","--job","api")
        self.assertEqual(p.returncode,0,p.stderr)
        d=json.loads(p.stdout)
        self.assertEqual(d["matching_lines"],56)
        self.assertEqual(d["omitted_matches"],16)
        self.assertNotIn("secret-token",p.stdout)
        self.assertEqual(d["locations"][0]["line"],2)
        self.assertEqual(d["status"],"DIAGNOSTIC_ONLY")

    def test_log_unplanned_job_rejected(self):
        self.assertEqual(self.call("report.py","log-index","--job","unknown").returncode,2)

    def test_compact_omissions_explicit(self):
        gate={"status":"BLOCKED","snapshot":{},"counts":{},"test_design":{},
              "job_statuses":{str(x):"BLOCKED" for x in range(55)},"browser_cases":[],"metrics":{},
              "failures":[],"blocked":["secret actual error"]}
        d=report.compact({},gate,self.run)
        self.assertEqual(d["nonpassing_jobs"]["omitted"],15)
        self.assertNotIn("secret actual error",json.dumps(d))


if __name__=="__main__":
    unittest.main()
