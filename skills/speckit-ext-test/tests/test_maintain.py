"""Maintenance contract tests using actual local HTTP/SQLite and synthetic review metadata."""
import json
import sys
from pathlib import Path
import unittest
import test_runtime
import maintain as m
import knowledge as k
import reconcile as r
import runtime
import runtime_session as session
import scope_contract as sc
import verify
from design_fixture import prepare_design


class MaintenanceTests(unittest.TestCase):
    def setUp(self):
        self.rt=test_runtime.RuntimeTests("test_real_owned_process_job_gate_cleanup")
        self.rt.setUp()
        self.addCleanup(self.rt.doCleanups)
        self.root,self.run=self.rt.root,self.rt.run
        self.f=self.rt.f
        self.plan=self.rt.plan
        self.ref={"job":"api","case":"Demo::works"}
        self.native=False
        self.defect=False
        self.prepare_catalog()

    def put(self,path,text):
        p=self.root/path
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_text(text,encoding="utf-8")
        return p

    def src(self,id_,kind,path,line=1):
        return {"id":id_,"kind":kind,"path":path,"start_line":line,"end_line":line,
                **k.fingerprint(self.root,path,line,line)}

    def git(self,*args):
        return r.git(self.root,*args)

    def prepare_catalog(self):
        self.put("spec.md","FR: quote amount is 100\n")
        self.put("approval.md","Synthetic approved fixture expectation\n")
        self.put("map-review.md","Synthetic map review\n")
        self.put("test_quote.py",
            "import json,urllib.request\nfrom pathlib import Path\n"
            "def test_quote():\n"
            "    result=json.load(urllib.request.urlopen("+repr(self.rt.url+"/quote")+",timeout=5))\n"
            "    Path("+repr(str(self.run/"operation.json"))+").write_text(json.dumps(result),encoding='utf-8')\n"
            "    assert result['amount']==100\n")
        self.put(".gitignore",r.RUNS+"/\nfixture.db\n__pycache__/\n.pytest_cache/\n")
        self.data={"schema_version":1,"sources":[self.src("S","spec","spec.md"),self.src("A","approval","approval.md"),
            self.src("V","review","map-review.md"),self.src("I","implementation","app.py",1),
            self.src("T","test","test_quote.py",6),self.src("D","test","test_quote.py",4)],
            "requirements":[{"id":"FR","rule_key":"amount","scope":"release","state":"CURRENT","source_refs":["S"],
                             "approval_ref":"A","review_ref":"V","relations":[]}],
            "features":[{"id":"F1","name":"Quote","aliases":[],"lifecycle":"ACTIVE","predecessors":[],
              "requirements":["FR"],"source_refs":["I"],"entrypoints":[{"kind":"api","source_ref":"I"}],
              "asset_ids":["TC"],"unknowns":[],"review_ref":"V","details":{"preconditions":[],
              "operations":["read quote"],"interfaces":["HTTP quote"],"data":["amount"],"side_effects":[]}}],
            "edges":[],"assets":[{"id":"TC","native_key":"Demo::works","path":"test_quote.py","feature_ids":["F1"],
                "requirement_ids":["FR"],"assertion_refs":["T"],"driver_refs":["D"],"review_ref":"V"}]}
        self.save_catalog()

    def save_catalog(self):
        self.put(k.CATALOG,json.dumps(self.data))

    def configure(self,native=False,defect=False):
        self.native=native
        self.defect=defect
        if native:
            self.ref={"job":"api","case":"test_quote::test_quote"}
            self.data["assets"][0]["native_key"]=self.ref["case"]
        self.save_catalog()
        self.git("config","core.autocrlf","false")
        self.git("add",".")
        self.git("commit","-qm","maintenance fixture baseline")
        self.plan["baseline"]=r.head(self.root)
        if defect:
            import sqlite3
            db=sqlite3.connect(self.root/"fixture.db")
            try:
                db.execute("update quote set amount=1")
                db.commit()
            finally:
                db.close()
        self.plan["requirements"]={"FR":[self.ref]}
        self.plan["scenarios"]={"SC":[self.ref]}
        self.plan["regressions"]={"feature:F1":[self.ref]}
        self.plan["asset_execution"]={"TC":{"path":"test_quote.py",**self.ref}}
        job=self.f.job
        job["artifacts"]=["operation.json"]
        if native:
            job["argv"]=[sys.executable,"-m","pytest","-p","no:cacheprovider","test_quote.py","-q",
                         "--junitxml="+str(self.run/"api.xml")]
        else:
            # Actual HTTP interaction and assertion with explicit synthetic JUnit
            # for stdlib self-tests; separate CI fixture uses real pytest JUnit.
            job["argv"]=[sys.executable,"-c","import json,urllib.request; from pathlib import Path; "
                "data=json.load(urllib.request.urlopen("+repr(self.rt.url+"/quote")+",timeout=5)); "
                "Path("+repr(str(self.run/"operation.json"))+").write_text(json.dumps(data),encoding='utf-8'); "
                "assert data['amount']==100; Path("+repr(str(self.f.report))+").write_text("+repr(self.f.xml)+",encoding='utf-8')"]
        self.rt.prepare()
        model=m.model_at(self.root)
        self.plan["maintenance"]={"schema_version":1,"mode":"all","feature_ids":["F1"],
                "checks":{token:{**self.ref,"artifact":"operation.json"} for token in m.checks(model,["F1"])}}
        spec={"schema_version":1,"mode":"catalog","catalog_sha256":r.catalog_hash(self.root),"scope":"release",
             "view":"target","feature_ids":["F1"],"requirement_ids":["FR"],"review":"scope.review.json",
             "extra_inputs":[],"asset_records":[]}
        facts=sc.facts(self.root,self.plan,spec,model)
        r.write_new(self.run/"scope.facts.json",facts)
        ev=self.run/"scope-evidence.md"
        ev.write_text("Synthetic scope reviewer",encoding="utf-8")
        review=dict(spec)
        review.pop("review")
        review.update(decision="APPROVED",reviewer="fixture",provenance="synthetic",unknowns_reviewed=True,
               scope_complete=True,reason="fixture",evidence=ev.name,evidence_sha256=r.digest(ev),
               extra_input_sha256={},scope_facts_sha256=r.digest(self.run/"scope.facts.json"),test_change_reviews=[])
        r.write_new(self.run/"scope.review.json",review)
        spec["review_sha256"]=r.digest(self.run/"scope.review.json")
        self.plan["knowledge_binding"]=spec
        self.f.put("plan.json",self.plan)
        for name in ("test-matrix.json","test-case-review.md","test-plan.md","test-plan-review.md"):
            (self.run/name).unlink()
        prepare_design(self.root,self.run,self.plan,"spec.md")

    def execute(self):
        value=session.session(self.root,self.run)
        self.assertEqual(value["status"],"EXECUTED_REVIEW_REQUIRED",value)
        gate=self.f.call("gate")
        self.assertEqual(gate.returncode,1 if self.defect else 0,gate.stderr+gate.stdout)
        return json.loads(gate.stdout)

    def review(self,decision="VERIFIED",issues=None,unknowns=True):
        evidence=self.run/"maintenance-evidence.md"
        evidence.write_text("Synthetic review of actual operation evidence",encoding="utf-8")
        self.f.put("maintenance.review.json",{"schema_version":1,"gate_sha256":r.digest(self.run/"gate.json"),
            "plan_sha256":r.digest(self.run/"plan.json"),"reviewer":"fixture","provenance":"synthetic",
            "evidence":evidence.name,"evidence_sha256":r.digest(evidence),"unknowns_resolved":unknowns,
            "checks":{key:{"decision":decision,"reason":"reviewed fixture"} for key in self.plan["maintenance"]["checks"]},
            "issues":issues or []})

    def test_inventory_no_runtime(self):
        result=m.inventory(self.root,self.run,"all",["specs"])
        self.assertEqual(result["runtime_status"],"NOT_RUN")
        self.assertGreater(result["operation_checks"],0)
        self.assertEqual(result["features"],1)

    def test_full_scope_and_checks_cannot_be_omitted(self):
        self.configure()
        self.plan["maintenance"]["checks"].pop(next(iter(self.plan["maintenance"]["checks"])))
        with self.assertRaises(ValueError):
            m.plan_contract(self.root,self.run,self.plan)

    def test_all_scope_requires_every_active_feature(self):
        self.configure()
        self.plan["maintenance"]["feature_ids"]=[]
        with self.assertRaises(ValueError):
            m.plan_contract(self.root,self.run,self.plan)

    def test_runtime_binding_required(self):
        self.configure()
        self.plan.pop("runtime_binding")
        with self.assertRaises(ValueError):
            m.plan_contract(self.root,self.run,self.plan)

    def test_known_defect_requires_mapped_regression(self):
        self.data["sources"].append(self.src("H","history","approval.md"))
        self.data["known_defects"]=[{"id":"DEF1","feature_ids":["F1"],"asset_ids":["TC"],"source_refs":["H"],"review_ref":"V"}]
        self.configure()
        facts=r.read_json(self.run/"scope.facts.json")
        self.assertEqual(facts["required_defects"],{"DEF1":["TC"]})
        with self.assertRaises(ValueError):
            verify.assets.binding(self.root,self.run,self.plan)

    def test_operation_artifact_must_be_planned(self):
        self.configure()
        self.plan["maintenance"]["checks"][next(iter(self.plan["maintenance"]["checks"]))]["artifact"]="unplanned.json"
        with self.assertRaises(ValueError):
            m.plan_contract(self.root,self.run,self.plan)

    def test_actual_operation_history_and_stale_invalidation(self):
        self.configure()
        self.execute()
        self.review()
        result=m.record(self.root,self.run)
        self.assertEqual(result["maintenance_status"],"VERIFIED_SCOPE")
        self.assertEqual(result["features"],{"VERIFIED_IN_RUN":1})
        self.assertEqual(result["assets"],{"VALID_IN_RUN":1})
        history=m.history(self.root,"F1",10,0)
        self.assertEqual(history["runtime_status"],"NOT_RUN")
        self.assertEqual(history["records"]["items"][0]["state"],"SOURCE_MATCH_REVIEW_REQUIRED")
        self.put("spec.md","FR changed\n")
        history=m.history(self.root,"F1",10,0)
        self.assertEqual(history["records"]["items"][0]["state"],"STALE")
        self.assertEqual(history["records"]["items"][0]["features"],{"F1":"STALE"})

    def test_trust_projection_is_current_source_evidence_only(self):
        self.configure()
        self.execute()
        self.review()
        m.record(self.root,self.run)
        result=m.trust(self.root,self.run,"F1")
        self.assertEqual(result["evidence_state"],"RECALCULATED")
        self.assertEqual(result["counts"],{"FRESH":1,"VALID":1})
        self.assertEqual(result["runtime_status"],"NOT_RUN")
        self.assertEqual(result["status"],"KNOWLEDGE_PROJECTION_ONLY")
        self.put("spec.md","FR changed\n")
        result=m.trust(self.root,self.run,"F1")
        self.assertEqual(result["counts"],{"STALE":2})

    def test_trust_tampered_projection_and_raw_artifact_never_promote(self):
        self.configure()
        self.execute()
        self.review()
        m.record(self.root,self.run)
        path=self.run/"maintenance.result.json"
        data=path.read_bytes()
        changed=json.loads(data)
        changed["features"]["F1"]="UNVERIFIED"
        path.write_text(json.dumps(changed),encoding="utf-8")
        self.assertEqual(m.trust(self.root,self.run,"F1")["counts"],{"UNVERIFIED":2})
        path.write_bytes(data)
        (self.run/"api.target-usage.json").write_text("{}",encoding="utf-8")
        self.assertEqual(m.trust(self.root,self.run,"F1")["counts"],{"UNVERIFIED":2})

    def test_trust_unresolved_maintenance_stays_unverified(self):
        self.configure()
        self.execute()
        self.review(unknowns=False)
        m.record(self.root,self.run)
        self.assertEqual(m.trust(self.root,self.run,"TC")["counts"],{"UNVERIFIED":2})

    def test_tampered_operation_evidence_rejected(self):
        self.configure()
        self.execute()
        self.review()
        (self.run/"operation.json").write_text("{}",encoding="utf-8")
        with self.assertRaises(ValueError):
            m.record(self.root,self.run)

    def test_unresolved_review_never_promotes(self):
        self.configure()
        self.execute()
        self.review(unknowns=False)
        value=m.record(self.root,self.run)
        self.assertEqual(value["maintenance_status"],"INCOMPLETE")
        self.assertEqual(value["features"],{"UNVERIFIED":1})

    def test_product_label_on_passing_run_rejected(self):
        self.configure()
        self.execute()
        evidence=self.run/"diagnosis.md"
        evidence.write_text("Synthetic incorrect diagnosis",encoding="utf-8")
        self.review(issues=[{"id":"DEF1","classification":"PRODUCT_DEFECT","feature_ids":["F1"],"asset_ids":["TC"],
            **self.ref,"evidence":evidence.name,"evidence_sha256":r.digest(evidence),"reason":"fixture"}])
        with self.assertRaises(ValueError):
            m.record(self.root,self.run)

if __name__=="__main__":
    unittest.main()
