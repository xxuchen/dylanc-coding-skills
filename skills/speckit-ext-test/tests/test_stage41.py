"""Stage 4.1 remediation regressions, not complete FR acceptance."""
import copy
import json
import unittest

import test_reconcile as f3
import test_verify as fv
import test_diagnostic as fd
import test_runtime as f4
import runtime_session
import sqlite3
import sys
import diagnostic
import runtime
import verify


class Stage41Tests(unittest.TestCase):
    def fixture(self,cls,name):
        f=cls(name)
        f.setUp()
        self.addCleanup(f.doCleanups)
        return f

    def test_c01_managed_service_requires_runtime(self):
        f=self.fixture(f3.Stage3Tests,"test_bound_gate_positive")
        f.data["features"][0]["entrypoints"][0]["kind"]="api"
        f.save_catalog()
        plan=f.make_plan()
        f.bind(plan)
        with self.assertRaisesRegex(ValueError,"managed service"):
            runtime.contract(f.root,f.run,plan)

    def test_core_plan_keeps_quality_policy(self):
        f=self.fixture(fv.GateTests,"test_pass")
        plan=copy.deepcopy(f.plan)
        plan["core_workflow"]=True
        plan["metrics"]={}
        with self.assertRaisesRegex(ValueError,"missing managed metric"):
            verify.quality_binding(f.root,f.run_dir,plan)
        plan["metrics"]={name:{"minimum":floor} for name,floor in verify.METRIC_FLOORS.items()}
        self.assertIsNone(verify.quality_binding(f.root,f.run_dir,plan))

    def test_core_web_does_not_require_extra_runtime_identity_binding(self):
        f=self.fixture(fv.GateTests,"test_pass")
        plan=copy.deepcopy(f.plan)
        plan["core_workflow"]=True
        plan["browser"]={"required":True}
        # Real browser/API/DB artifacts and environment review remain mandatory
        # through the normal plan/browser gates; identity adapters are opt-in.
        self.assertIsNone(runtime.contract(f.root.resolve(),f.run_dir.resolve(),plan))

    def test_c11_new_unmanaged_run_requires_core_marker(self):
        f=self.fixture(fv.GateTests,"test_pass")
        plan=copy.deepcopy(f.plan)
        plan.pop("core_workflow")
        plan["metrics"]={}
        f.put("plan.json",plan)
        with self.assertRaisesRegex(ValueError,"core_workflow=true"):
            verify.quality_binding(f.root,f.run_dir,plan)
        result=f.call("freeze")
        self.assertEqual(result.returncode,2,result.stdout+result.stderr)
        self.assertIn("core_workflow=true",result.stderr)
        self.assertFalse((f.run_dir/"freeze.json").exists())

    def test_c11_preexisting_frozen_legacy_run_is_read_only_compatible(self):
        f=self.fixture(fv.GateTests,"test_pass")
        plan=copy.deepcopy(f.plan)
        plan.pop("core_workflow")
        plan["metrics"]={}
        f.put("plan.json",plan)
        (f.run_dir/"freeze.json").write_text(
            json.dumps({"plan_sha256":verify.digest(f.run_dir/"plan.json")}),encoding="utf-8")
        with self.assertRaisesRegex(ValueError,"read-only reuse candidates"):
            verify.quality_binding(f.root,f.run_dir,plan)
        self.assertIsNone(verify.quality_binding(f.root,f.run_dir,plan,allow_legacy_frozen=True))
        run=f.call("run")
        self.assertEqual(run.returncode,2,run.stdout+run.stderr)
        self.assertIn("read-only reuse candidates",run.stderr)
        gate=f.call("gate")
        self.assertEqual(gate.returncode,2,gate.stdout+gate.stderr)
        self.assertIn("read-only reuse candidates",gate.stderr)

    def test_c02_lower_floor_without_approval_blocks(self):
        f=self.fixture(fv.GateTests,"test_pass")
        f.plan["metrics"]={"changed_line":{"minimum":0}}
        f.put("plan.json",f.plan)
        result=f.call("freeze")
        self.assertEqual(result.returncode,2,result.stdout+result.stderr)
        self.assertIn("quality floor",result.stderr)

    def test_c02_managed_metric_omission_requires_explicit_approval(self):
        f=self.fixture(f3.Stage3Tests,"test_bound_gate_positive")
        plan=f.make_plan()
        f.bind(plan)
        verify.quality_binding(f.root,f.run,plan)
        plan.pop("quality_policy")
        with self.assertRaisesRegex(ValueError,"missing managed metric"):
            verify.quality_binding(f.root,f.run,plan)

    def test_c02_explicit_policy_bound_and_drift_rejected(self):
        f=self.fixture(fv.GateTests,"test_pass")
        f.plan["metrics"]={"changed_line":{"minimum":80}}
        ev=f.run_dir/"policy.md"
        ev.write_text("Synthetic approved exception to line coverage 80 for this fixture only",encoding="utf-8")
        f.put("policy.json",{"schema_version":1,"decision":"APPROVED","reviewer":"fixture",
              "provenance":"synthetic","target":f.plan["target"],"baseline":f.plan["baseline"],
              "exceptions":{"changed_line":{"default":90,"minimum":80}},
              "omissions":{"changed_branch":"not applicable in this synthetic fixture",
                           "core_mutation":"not applicable in this synthetic fixture"},
              "evidence":ev.name,"evidence_sha256":verify.digest(ev),"reason":"fixture"})
        f.plan["quality_policy"]={"review":"policy.json","sha256":verify.digest(f.run_dir/"policy.json")}
        f.freeze()
        ev.write_text("changed",encoding="utf-8")
        result=f.call("run","--job","api")
        self.assertEqual(result.returncode,2,result.stdout+result.stderr)

    def test_c03_constant_dead_guard_blocks_update(self):
        f=self.fixture(f3.Stage3Tests,"test_bound_gate_positive")
        f.request(f.old.replace("expect(price).toBe(100);","if (false) {\nexpect(price).toBe(100);\n}"))
        with self.assertRaisesRegex(ValueError,"constant-dead"):
            f.apply()
        self.assertEqual((f.root/f.test).read_text(),f.old)

    def test_c04_retirement_without_replacement_blocks(self):
        f=self.fixture(f3.Stage3Tests,"test_bound_gate_positive")
        f.data["assets"][0]["lifecycle"]="RETIRED"
        expected=f.publication()
        with self.assertRaisesRegex(ValueError,"retirement"):
            f3.r.publish(f.root,f.run,"catalog.candidate.json","catalog.review.json",expected)

    def test_c04_reviewed_replacement_preserves_coverage(self):
        f=self.fixture(f3.Stage3Tests,"test_bound_gate_positive")
        old=f.data["assets"][0]
        new=copy.deepcopy(old)
        new.update(id="TC2",native_key="Demo::replacement")
        f.data["assets"].append(new)
        f.data["features"][0]["asset_ids"].append("TC2")
        old.update(lifecycle="RETIRED",retirement={"replacement_asset_ids":["TC2"],
                   "review_ref":"V","reason":"synthetic equivalent case"})
        expected=f.publication()
        result=f3.r.publish(f.root,f.run,"catalog.candidate.json","catalog.review.json",expected)
        self.assertEqual(result["status"],"PUBLISHED_UNVERIFIED")
        self.assertEqual(f.model()["assets"]["TC2"]["lifecycle"] if "lifecycle" in new else "ACTIVE","ACTIVE")

    def test_c04_replacement_cannot_drop_one_retired_obligation(self):
        f=self.fixture(f3.Stage3Tests,"test_bound_gate_positive")
        old=f.data["assets"][0]
        new=copy.deepcopy(old)
        new.update(id="TC2",native_key="Demo::partial-replacement",
                   requirement_ids=["R1"],assertion_refs=["T"],
                   assertion_obligations={"T":["R1"]})
        f.data["assets"].append(new)
        f.data["features"][0]["asset_ids"].append("TC2")
        old.update(lifecycle="RETIRED",retirement={"replacement_asset_ids":["TC2"],
                   "review_ref":"V","reason":"synthetic partial replacement"})
        before=f3.r.catalog_hash(f.root)
        expected=f.publication()
        with self.assertRaisesRegex(ValueError,"replacement assets omit retired asset obligation"):
            f3.r.publish(f.root,f.run,"catalog.candidate.json","catalog.review.json",expected)
        self.assertEqual(f3.r.catalog_hash(f.root),before)

    def test_c05_dependency_deletion_blocks(self):
        f=self.fixture(f3.Stage3Tests,"test_bound_gate_positive")
        f.data["edges"]=[]
        expected=f.publication()
        with self.assertRaisesRegex(ValueError,"historical stable"):
            f3.r.publish(f.root,f.run,"catalog.candidate.json","catalog.review.json",expected)

    def test_c06_wrong_real_database_connection_blocks_gate(self):
        f=self.fixture(f4.RuntimeTests,"test_real_owned_process_job_gate_cleanup")
        with sqlite3.connect(f.root/"fixture.db") as con:
            con.execute("UPDATE quote SET amount=1")
        with sqlite3.connect(f.root/"other.db") as con:
            con.executescript("CREATE TABLE quote(amount INTEGER); INSERT INTO quote VALUES(100);")
        # Approved direct target remains API. Even a swallowed wrong-DB
        # exception followed by a synthetic success report cannot pass.
        f.f.job["argv"]=[sys.executable,"-c",
            "import sqlite3\nfrom pathlib import Path\ntry:\n"
            "    db=sqlite3.connect('other.db')\n"
            "    assert db.execute('select amount from quote').fetchone()==(100,)\n"
            "except RuntimeError:\n    pass\n"
            "Path("+repr(str(f.f.report))+").write_text("+repr(f.f.xml)+",encoding='utf-8')"]
        f.prepare()
        result=runtime_session.session(f.root,f.run)
        self.assertEqual(result["status"],"EXECUTED_REVIEW_REQUIRED",result)
        gate=f.f.call("gate")
        self.assertEqual(gate.returncode,2,gate.stdout+gate.stderr)
        data=json.loads(gate.stdout)
        self.assertEqual(data["status"],"BLOCKED")
        record=json.loads((f.run/"api.target-usage.json").read_text(encoding="utf-8"))
        self.assertIn("sqlite",record["violations"])
        self.assertTrue(json.loads((f.run/"api.result.json").read_text(encoding="utf-8"))["runtime_usage_error"])

    def test_c06_no_actual_connection_does_not_pass(self):
        f=self.fixture(f4.RuntimeTests,"test_real_owned_process_job_gate_cleanup")
        f.f.job["argv"]=[sys.executable,"-c","from pathlib import Path; Path("+
                        repr(str(f.f.report))+").write_text("+repr(f.f.xml)+",encoding='utf-8')"]
        f.prepare()
        result=runtime_session.session(f.root,f.run)
        self.assertEqual(result["status"],"EXECUTED_REVIEW_REQUIRED",result)
        gate=f.f.call("gate")
        self.assertEqual(gate.returncode,2,gate.stdout+gate.stderr)
        self.assertEqual(json.loads(gate.stdout)["status"],"BLOCKED")

    def test_c07_original_bound_input_drift_blocks_diagnostic(self):
        f=self.fixture(fd.DiagnosticTests,"test_actual_retry_success_never_overrides_original_failure")
        # Original binding is a synthetic frozen source record, specifically
        # testing original evidence() path; full managed diagnostic is separate.
        path=f.origin/"freeze.json"
        seal=json.loads(path.read_text(encoding="utf-8"))
        seal["knowledge_binding"]={"sources":{"local-state.txt":verify.digest(f.state)}}
        path.write_text(json.dumps(seal),encoding="utf-8")
        diagnostic.evidence(f.root,f.origin)
        f.state.write_text("changed",encoding="utf-8")
        with self.assertRaisesRegex(ValueError,"original bound input changed"):
            diagnostic.evidence(f.root,f.origin)

    def test_c08_linked_ignored_input_blocks_snapshot(self):
        f=self.fixture(fv.GateTests,"test_pass")
        (f.root/".gitignore").write_text(".specify/verification/runs/\nignored.txt\n",encoding="utf-8")
        target=f.root/"ignored.txt"
        target.write_text("first",encoding="utf-8")
        try:
            (f.root/"link.txt").symlink_to(target)
        except (OSError,NotImplementedError):
            self.skipTest("symlink creation unavailable")
        with self.assertRaisesRegex(ValueError,"redirected source"):
            verify.snapshot(f.root.resolve())
        self.assertIsNone(verify.content_snapshot(f.root.resolve()))


if __name__=="__main__":
    unittest.main()
