"""Bounded diagnostic attempt tests. Actual subprocess, synthetic approval and JUnit."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import diagnostic as d
import reconcile as r
import test_verify
from design_fixture import prepare_design, approve_fixture_quality


class DiagnosticTests(unittest.TestCase):
    def setUp(self):
        self.f=test_verify.GateTests("test_pass")
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.root=self.f.root.resolve()
        self.origin=self.f.run_dir.resolve()
        self.f.root=self.root
        self.f.run_dir=self.origin
        self.f.report=self.origin/"api.xml"
        (self.root/".gitignore").write_text(r.RUNS+"/\nlocal-state.txt\n",encoding="utf-8")
        self.state=self.root/"local-state.txt"
        self.state.write_text("bad",encoding="utf-8")
        self.f.job["argv"]=[sys.executable,"-c","from pathlib import Path; import sys; "
            "bad=Path('local-state.txt').read_text()=='bad'; "
            "xml='<testsuite tests=\"1\"><testcase classname=\"Demo\" name=\"works\">'+"
            "('<failure>observed defect</failure>' if bad else '')+'</testcase></testsuite>'; "
            "Path("+repr(str(self.f.report))+").write_text(xml,encoding='utf-8'); sys.exit(1 if bad else 0)"]
        self.f.plan["metrics"]={}
        self.f.job["artifacts"]=[]
        approve_fixture_quality(self.origin,self.f.plan)
        self.f.freeze()
        out=self.f.call("run","--job","api")
        self.assertEqual(out.returncode,1,out.stderr+out.stdout)
        self.f.gate("FAIL",1)
        self.original=(self.origin/"gate.json").read_bytes()
        ev=self.origin/"diagnostic-review.md"
        ev.write_text("Synthetic review; only local fixture state read",encoding="utf-8")
        self.req={"schema_version":1,"original_gate_sha256":r.digest(self.origin/"gate.json"),
            "attempt_ids":["attempt1"],"decision":"APPROVED","reviewer":"fixture","provenance":"synthetic",
            "reason":"bounded diagnosis","evidence":ev.name,"evidence_sha256":r.digest(ev),
            "read_only_side_effects_reviewed":True}
        r.write_new(self.origin/d.REQUEST,self.req)

    def prepare(self,attempt="attempt1"):
        run=self.root/r.RUNS/attempt
        run.mkdir()
        plan=copy.deepcopy(self.f.plan)
        plan["jobs"][0]["argv"][2]=plan["jobs"][0]["argv"][2].replace(repr(str(self.f.report)),repr(str(run/"api.xml")))
        plan["diagnostic_of"]={"origin_run":self.origin.name,"request_sha256":r.digest(self.origin/d.REQUEST)}
        approve_fixture_quality(run,plan)
        r.write_new(run/"plan.json",plan)
        for name in ("design.md","review.md","review.json"):
            (run/name).write_bytes((self.origin/name).read_bytes())
        prepare_design(self.root,run,plan,"spec.md")
        return run,plan

    def call(self,run,action,*args):
        return subprocess.run([sys.executable,str(test_verify.SCRIPT),action,"--root",str(self.root),
             "--run-id",run.name,*args],capture_output=True,text=True)

    def test_actual_retry_success_never_overrides_original_failure(self):
        run,plan=self.prepare()
        self.state.write_text("good",encoding="utf-8")
        result=self.call(run,"freeze")
        self.assertEqual(result.returncode,0,result.stderr)
        result=self.call(run,"run","--job","api")
        self.assertEqual(result.returncode,0,result.stderr)
        result=self.call(run,"gate")
        self.assertEqual(result.returncode,2,result.stderr+result.stdout)
        gate=json.loads(result.stdout)
        self.assertEqual(gate["status"],"BLOCKED")
        self.assertEqual(gate["blocked"],[d.ONLY])
        history=d.report(self.root,self.origin)
        self.assertEqual(history["status"],"VARIATION_OBSERVED")
        self.assertEqual((self.origin/"gate.json").read_bytes(),self.original)
        self.assertEqual(self.call(run,"run","--job","api").returncode,2)

    def test_unapproved_attempt_rejected(self):
        run,plan=self.prepare("attempt2")
        self.assertEqual(self.call(run,"freeze").returncode,2)

    def test_changed_native_command_rejected(self):
        run,plan=self.prepare()
        plan["jobs"][0]["argv"]=[sys.executable,"-c","print('fake')"]
        with self.assertRaises(ValueError):
            d.contract(self.root,run,plan)

    def test_more_than_two_attempts_rejected(self):
        self.req["attempt_ids"]=["attempt1","attempt2","attempt3"]
        (self.origin/d.REQUEST).write_text(json.dumps(self.req),encoding="utf-8")
        with self.assertRaises(ValueError):
            d.request(self.root,self.origin)

    def test_original_evidence_tamper_rejected(self):
        run,plan=self.prepare()
        (self.origin/"api.xml").write_text("<testsuite/>",encoding="utf-8")
        with self.assertRaises(ValueError):
            d.contract(self.root,run,plan)


if __name__=="__main__":
    unittest.main()
