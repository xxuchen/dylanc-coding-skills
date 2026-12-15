"""Actual subprocess/HTTP/SQLite fixture tests. Approval records are synthetic."""
import json
import os
from pathlib import Path
import socket
import sqlite3
import subprocess
import sys
import unittest
import uuid
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import test_verify
import runtime
import runtime_session as session
import reconcile as r
import verify
from design_fixture import prepare_design, approve_fixture_quality


SERVER=Path(__file__).resolve().parent/"fixtures"/"runtime_app.py"


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.f=test_verify.GateTests("test_pass")
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        f=self.f
        f.root=f.root.resolve()
        self.root=f.root
        self.run=f.run_dir.resolve()
        f.run_dir=self.run
        (self.root/".gitignore").write_text(r.RUNS+"/\nfixture.db\n",encoding="utf-8")
        with socket.socket() as s:
            s.bind(("127.0.0.1",0))
            self.port=s.getsockname()[1]
        self.url="http://127.0.0.1:"+str(self.port)
        (self.root/"app.py").write_bytes(SERVER.read_bytes())
        config=self.root/runtime.CONFIG
        config.parent.mkdir(parents=True,exist_ok=True)
        config.write_text(json.dumps({"environment":{"mode":"development","name":"fixture","database_identity":True},
                                      "runtime_identity_required":True}),encoding="utf-8")
        db=sqlite3.connect(self.root/"fixture.db")
        try:
            db.executescript("create table identity(target text); insert into identity values('disposable-db');"
                             "create table quote(amount integer); insert into quote values(100);")
            db.commit()
        finally:
            db.close()
        instance=r.sha(uuid.uuid4().bytes)
        inputs={"app.py":r.digest(self.root/"app.py")}
        expected={"build":runtime.canonical(inputs),"config":r.digest(config),
                  "target":r.sha(b"disposable-db"),"instance":instance}
        # Same actual server reports its connected SQLite marker; separate
        # component declarations do not imply independent database attestation.
        owned={"id":"api","kind":"backend","url":self.url+"/identity","expected":expected,"inputs":inputs,
               "launch":{"argv":[sys.executable,"app.py",str(self.port),instance],"cwd":".",
                         "executable_sha256":r.digest(Path(sys.executable)),"startup_timeout":30,
                         "foreground_single_process":True}}
        database={"id":"db","kind":"database","url":self.url+"/identity","expected":expected,"inputs":inputs}
        self.spec={"schema_version":1,"config_sha256":r.digest(config),"components":[owned,database],
                   "external_segments":[],"review":"runtime.review.json"}
        self.plan=f.plan
        self.plan["metrics"]={}
        self.targets={"http":["api"],"sqlite":{}}
        self.plan["runtime_binding"]=self.spec
        # Test actual business response; report is a fixture-generated JUnit,
        # not a claim that a native third-party framework ran.
        job=f.job
        job["artifacts"]=[]
        job["argv"]=[sys.executable,"-c",
             "import urllib.request,json; from pathlib import Path; "
             "data=json.load(urllib.request.urlopen("+repr(self.url+"/quote")+",timeout=5)); "
             "assert data['amount']==100; Path("+repr(str(f.report))+").write_text("+repr(f.xml)+",encoding='utf-8')"]
        self.prepare()

    def prepare(self):
        approve_fixture_quality(self.run,self.plan)
        self.spec["job_targets"]={"api":{"adapter":"python-audit","job_sha256":runtime.canonical(self.f.job),**self.targets}}
        evidence=self.run/"runtime-review.md"
        evidence.write_text("Synthetic safety review of local disposable process",encoding="utf-8")
        review={"schema_version":1,"contract_sha256":runtime.canonical({k:v for k,v in self.spec.items()
                      if k not in {"review","review_sha256"}}),"decision":"APPROVED",
                "reviewer":"fixture","provenance":"synthetic","evidence":evidence.name,
                "evidence_sha256":r.digest(evidence),"targets_reviewed":True,"side_effects_reviewed":True}
        self.f.put("runtime.review.json",review)
        self.spec["review_sha256"]=r.digest(self.run/"runtime.review.json")
        self.f.put("plan.json",self.plan)
        # prepare_design writes fresh files; call only once per test setup.
        if not (self.run/"test-matrix.json").exists():
            prepare_design(self.root,self.run,self.plan,"spec.md")

    def test_thin_execute_routes_managed_session_and_leaves_final_gate(self):
        import report
        value,code=report.execute_plan(self.root,self.run)
        self.assertEqual(code,0,value)
        self.assertEqual(value["status"],"EXECUTED_REVIEW_REQUIRED")
        self.assertEqual(value["execution_mode"],"managed_foreground")
        self.assertFalse((self.run/"gate.json").exists())
        self.assertTrue((self.run/"runtime.cleanup.json").is_file())
        with self.assertRaises(ValueError):
            report.execute_plan(self.root,self.run)
        self.assertEqual(self.f.call("gate").returncode,0)

    def test_real_owned_process_job_gate_cleanup(self):
        value=session.session(self.root,self.run)
        self.assertEqual(value["status"],"EXECUTED_REVIEW_REQUIRED",value)
        self.assertEqual(value["cleanup"],"DIRECT_CHILDREN_STOPPED",value)
        self.assertEqual(value["jobs"],{"api":0})
        self.assertFalse(session.listening(self.url))
        p=self.f.call("gate")
        self.assertEqual(p.returncode,0,p.stderr+p.stdout)
        gate=json.loads(p.stdout)
        self.assertEqual(gate["runtime_identity"],"RECORDED_MATCH")
        self.assertIn("runtime.cleanup.json",gate["input_hashes"])

    def test_wrong_actual_database_identity_blocks_before_freeze(self):
        self.spec["components"][0]["expected"]["target"]=r.sha(b"wrong-db")
        self.spec["components"][0]["launch"]["startup_timeout"]=2
        self.prepare()
        value=session.session(self.root,self.run)
        self.assertEqual(value["status"],"BLOCKED")
        self.assertFalse((self.run/"freeze.json").exists())
        self.assertFalse(session.listening(self.url))

    def test_occupied_port_never_killed(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1",self.port))
            s.listen()
            with self.assertRaises(ValueError):
                session.session(self.root,self.run)
            self.assertTrue(session.listening(self.url))
        self.assertFalse((self.run/"runtime.pending.json").exists())

    def test_windows_unknown_listener_table_fails_closed(self):
        with patch.object(session.os,"name","nt"), patch.object(session,"windows_listeners",side_effect=ValueError("unavailable")):
            with self.assertRaises(ValueError):
                session.listening(self.url)

    def test_config_change_rejected(self):
        (self.root/runtime.CONFIG).write_text("{}",encoding="utf-8")
        with self.assertRaises(ValueError):
            runtime.contract(self.root,self.run,self.plan)

    def test_missing_required_external_evidence_rejected(self):
        self.spec["external_segments"]=[{"id":"carrier","mode":"sandbox","required_real":True}]
        self.prepare()
        with self.assertRaises(ValueError):
            runtime.contract(self.root,self.run,self.plan)

    def test_nonloopback_rejected(self):
        self.spec["components"][0]["url"]="http://192.0.2.1:8080/identity"
        self.prepare()
        with self.assertRaises(ValueError):
            runtime.contract(self.root,self.run,self.plan)

    def test_required_runtime_cannot_be_omitted(self):
        self.plan.pop("runtime_binding")
        with self.assertRaises(ValueError):
            runtime.contract(self.root,self.run,self.plan)

    def test_other_run_pending_blocks_runtime(self):
        path=self.root/r.RUNS/"other"
        path.mkdir()
        (path/"runtime.pending.json").write_text("{}",encoding="utf-8")
        with self.assertRaises(ValueError):
            runtime.contract(self.root,self.run,self.plan)

    def test_database_target_changes_during_job_blocks_gate(self):
        self.targets={"http":[],"sqlite":{"db":"fixture.db"}}
        self.f.job["argv"]=[sys.executable,"-c",
              "import sqlite3; from pathlib import Path; "
              "db=sqlite3.connect('fixture.db'); db.execute(\"update identity set target='changed-db'\"); "
              "db.commit(); db.close(); Path("+repr(str(self.f.report))+").write_text("+repr(self.f.xml)+",encoding='utf-8')"]
        self.prepare()
        # Rebuild pre-execution fixture documents after changing the synthetic job.
        for name in ("test-matrix.json","test-case-review.md","test-plan.md","test-plan-review.md"):
            (self.run/name).unlink()
        prepare_design(self.root,self.run,self.plan,"spec.md")
        result=session.session(self.root,self.run)
        self.assertEqual(result["jobs"],{"api":1},result)
        record=r.read_json(self.run/"api.result.json")
        self.assertIsNone(record["runtime_after"])
        self.assertTrue(record["runtime_error"])
        gate=self.f.call("gate")
        self.assertEqual(gate.returncode,2,gate.stderr+gate.stdout)
        self.assertEqual(json.loads(gate.stdout)["status"],"BLOCKED")

    def test_cleanup_tamper_blocks_gate(self):
        value=session.session(self.root,self.run)
        self.assertEqual(value["status"],"EXECUTED_REVIEW_REQUIRED",value)
        p=self.run/"runtime.cleanup.json"
        data=r.read_json(p)
        data["components"]["api"]["endpoint_closed"]=False
        p.write_text(json.dumps(data),encoding="utf-8")
        result=self.f.call("gate")
        self.assertEqual(result.returncode,2,result.stderr+result.stdout)
        self.assertEqual(json.loads(result.stdout)["status"],"BLOCKED")

    def test_reused_challenge_rejected(self):
        bound=runtime.contract(self.root,self.run,self.plan)
        records={c["id"]:{"identity_sha256":runtime.canonical(c["expected"]),"challenge_sha256":r.sha(b"same"),"pid":1}
                 for c in bound["components"]}
        item={"status":"IDENTITY_MATCH","contract_sha256":bound["contract_sha256"],"components":records}
        with self.assertRaises(ValueError):
            runtime.validate_observations(bound,item,item)


if __name__=="__main__":
    unittest.main()
