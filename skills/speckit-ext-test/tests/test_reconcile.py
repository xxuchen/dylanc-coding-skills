"""Stage-three mechanics against disposable Git repositories, not semantic approval."""
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import knowledge as k
import reconcile as r
import assets as a
import scope_contract as sc
import verify
from design_fixture import prepare_design, approve_fixture_quality


class Stage3Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name).resolve()
        for args in (["init","-q"],["config","user.email","fixture@example.invalid"],
                     ["config","user.name","Fixture"],["config","core.autocrlf","false"]):
            self.git(*args)
        self.put(".gitignore",r.RUNS+"/\nlocal.json\n")
        self.put("specs/quote/spec.md","FR-001 price 100\nFR-002 currency USD\n")
        self.put("specs/amend/spec.md","FR-001 price 90\n")
        self.put("decisions/approval.md","Synthetic approved authority only\n")
        self.put("decisions/review.md","Synthetic review only\n")
        self.put("src/Quote.java","class Quote {}\n")
        self.put("src/Order.java","class Order {}\n")
        self.put("src/Bol.java","class Bol {}\n")
        self.test="tests/quote.spec.ts"
        self.old="const locator='old';\nexpect(price).toBe(100);\nexpect(currency).toBe('USD');\n"
        self.put(self.test,self.old)
        self.put("local.json",'{"mode":"dev"}\n')
        self.data=self.catalog()
        self.put(k.CATALOG,json.dumps(self.data))
        self.git("add",".")
        self.git("commit","-qm","fixture")
        self.base=r.head(self.root)
        self.run=self.root/r.RUNS/"stage3"
        self.run.mkdir(parents=True)
        self.baseline=self.root/r.RUNS/"baseline"
        self.baseline.mkdir(parents=True)
        r.write_new(self.baseline/"workspace.baseline.json",r.manifest(self.root,["local.json"]))

    def git(self,*args):
        return subprocess.check_output(["git","-C",str(self.root),*args],stderr=subprocess.STDOUT)

    def put(self,path,text):
        p=self.root/path
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_bytes(text.encode("utf-8"))
        return p

    def src(self,id_,kind,path,line):
        return {"id":id_,"kind":kind,"path":path,"start_line":line,"end_line":line,
                **k.fingerprint(self.root,path,line,line)}

    def req(self,id_,rule,state,sid,rels=None):
        return {"id":id_,"rule_key":rule,"scope":"release","state":state,"source_refs":[sid],
                "approval_ref":"A","review_ref":"V","relations":rels or []}

    def feat(self,id_,sid,reqs,assets):
        return {"id":id_,"name":id_,"aliases":[],"lifecycle":"ACTIVE","predecessors":[],
                "requirements":reqs,"source_refs":[sid],"entrypoints":[{"kind":"module","source_ref":sid}],
                "asset_ids":assets,"unknowns":[],"review_ref":"V",
                "details":{"preconditions":[],"operations":[],"interfaces":[],"data":[],"side_effects":[]}}

    def catalog(self):
        return {"schema_version":1,"sources":[
            self.src("S1","spec","specs/quote/spec.md",1),self.src("S2","spec","specs/quote/spec.md",2),
            self.src("S3","spec","specs/amend/spec.md",1),self.src("A","approval","decisions/approval.md",1),
            self.src("V","review","decisions/review.md",1),self.src("I1","implementation","src/Quote.java",1),
            self.src("I2","implementation","src/Order.java",1),self.src("I3","implementation","src/Bol.java",1),
            self.src("T","test",self.test,2),self.src("T2","test",self.test,3),self.src("D","test",self.test,1)],
            "requirements":[self.req("R1","price","CURRENT","S1"),self.req("R2","currency","CURRENT","S2")],
            "features":[self.feat("F1","I1",["R1","R2"],["TC"]),self.feat("F2","I2",[],[]),self.feat("F3","I3",[],[])],
            "edges":[{"id":"E1","from":"F2","to":"F1","kind":"call","source_refs":["I2"],"evidence_level":2,"unknowns":[]},
                     {"id":"E2","from":"F3","to":"F2","kind":"call","source_refs":["I3"],"evidence_level":2,"unknowns":[]}],
            "assets":[{"id":"TC","native_key":"Demo::works","path":self.test,"feature_ids":["F1"],
                       "requirement_ids":["R1","R2"],"assertion_refs":["T","T2"],"assertion_obligations":{"T":["R1"],"T2":["R2"]},"driver_refs":["D"],"review_ref":"V"}]}

    def save_catalog(self):
        self.put(k.CATALOG,json.dumps(self.data))

    def model(self):
        return k.validate(self.root,k.read_catalog(self.root,k.CATALOG))

    def test_git_committed_staged_untracked_and_deleted(self):
        self.put("src/Order.java","changed\n")
        self.git("add","src/Order.java")
        self.git("commit","-qm","committed change")
        self.put("src/Quote.java","staged\n")
        self.git("add","src/Quote.java")
        self.put("src/Quote.java","unstaged\n")
        self.put("src/New.java","@GetMapping(\"/new\")\n")
        (self.root/"src/Bol.java").unlink()
        d=r.git_changes(self.root,self.base)
        self.assertEqual(d["base"],self.base)
        self.assertEqual({x["layer"] for x in d["changes"]["src/Quote.java"]},{"staged","worktree"})
        self.assertIn("src/New.java",d["changes"])
        self.assertIn("src/Bol.java",d["changes"])
        self.assertIn("src/Order.java",d["changes"])

    def test_rename_both_paths(self):
        self.git("mv","src/Quote.java","src/NewQuote.java")
        d=r.git_changes(self.root,self.base)
        self.assertIn("src/Quote.java",d["changes"])
        self.assertIn("src/NewQuote.java",d["changes"])

    def test_unknown_base_expands(self):
        d=r.git_changes(self.root,None)
        self.assertTrue(d["unknown"])
        self.assertTrue(r.impacted(self.model(),[],d["unknown"])["expand_scope"])

    def test_hidden_flags_unknown(self):
        self.git("update-index","--assume-unchanged","src/Quote.java")
        self.assertTrue(r.git_changes(self.root,self.base)["unknown"])

    def test_manifest_ignored_runtime_input(self):
        old=r.read_json(self.baseline/"workspace.baseline.json")
        self.put("local.json",'{"mode":"different"}\n')
        new=r.manifest(self.root,["local.json"])
        self.assertEqual(r.compare(old,new)[0]["local.json"],"modified")

    def test_manifest_worktree_mismatch(self):
        old=r.read_json(self.baseline/"workspace.baseline.json")
        new=copy.deepcopy(old)
        new["workspace"]="different"
        with self.assertRaises(ValueError):
            r.compare(old,new)

    def test_manifest_excludes_runs(self):
        self.put(r.RUNS+"/stage3/output.log","local evidence")
        old=r.read_json(self.baseline/"workspace.baseline.json")
        self.assertEqual(r.compare(old,r.manifest(self.root,["local.json"]))[0],{})

    def test_transitive_impact(self):
        d=r.impacted(self.model(),["src/Quote.java"],[])
        self.assertEqual(set(d["regression_candidates"]),{"F1","F2","F3"})
        self.assertIn("TC",d["affected_assets"])
        self.assertEqual(set(d["affected_requirements"]),{"R1","R2"})

    def test_unknown_new_path_never_excluded(self):
        d=r.impacted(self.model(),["src/New.java"],[])
        self.assertTrue(d["expand_scope"])
        self.assertEqual(d["unmapped_paths"],["src/New.java"])
        self.assertTrue(d["core_smoke_and_exploration_required"])

    def test_config_change_expands(self):
        d=r.impacted(self.model(),["config/application.yml"],[])
        self.assertTrue(d["expand_scope"])
        self.assertEqual(d["shared_contract_paths"],["config/application.yml"])

    def test_stale_spec_propagates_without_diff(self):
        self.put("specs/quote/spec.md","FR-001 price 7\nFR-002 currency USD\n")
        d=r.impacted(self.model(),[],[])
        self.assertIn("F1",d["regression_candidates"])
        self.assertIn("TC",d["affected_assets"])

    def publication(self,old=None):
        prior=r.catalog_hash(self.root)
        expected=prior if old is None else old
        candidate=self.run/"catalog.candidate.json"
        candidate.write_text(json.dumps(self.data),encoding="utf-8")
        review={"schema_version":1,"old_sha256":expected,"candidate_sha256":r.digest(candidate),
                "reviewer":"synthetic reviewer","provenance":"synthetic independent fixture",
                "decision":"APPROVED","evidence_path":"decisions/review.md",
                "evidence_sha256":r.digest(self.root/"decisions/review.md")}
        r.write_new(self.run/"catalog.review.json",review)
        return expected

    def test_publish_cas(self):
        old=r.catalog_hash(self.root)
        self.data["features"][0]["name"]="Renamed"
        expected=self.publication()
        out=r.publish(self.root,self.run,"catalog.candidate.json","catalog.review.json",expected)
        self.assertEqual(out["status"],"PUBLISHED_UNVERIFIED")
        self.assertNotEqual(r.catalog_hash(self.root),old)

    def test_publish_wrong_generation_preserves_bytes(self):
        old=(self.root/k.CATALOG).read_bytes()
        expected=self.publication("0"*64)
        with self.assertRaises(ValueError):
            r.publish(self.root,self.run,"catalog.candidate.json","catalog.review.json",expected)
        self.assertEqual((self.root/k.CATALOG).read_bytes(),old)

    def test_publish_lock_conflict(self):
        expected=self.publication()
        with r.catalog_lock(self.root):
            with self.assertRaises(OSError):
                r.publish(self.root,self.run,"catalog.candidate.json","catalog.review.json",expected)

    def test_publish_failed_replace_preserves_prior(self):
        expected=self.publication()
        original=(self.root/k.CATALOG).read_bytes()
        with patch.object(r.os,"replace",side_effect=OSError("synthetic disk failure")):
            with self.assertRaises(OSError):
                r.publish(self.root,self.run,"catalog.candidate.json","catalog.review.json",expected)
        self.assertEqual((self.root/k.CATALOG).read_bytes(),original)

    def test_publish_stale_source_rejected(self):
        expected=self.publication()
        self.put("src/Quote.java","changed\n")
        with self.assertRaises(ValueError):
            r.publish(self.root,self.run,"catalog.candidate.json","catalog.review.json",expected)

    def test_publish_no_drop_history(self):
        self.data["features"].pop()
        self.data["edges"].pop()
        expected=self.publication()
        with self.assertRaises(ValueError):
            r.publish(self.root,self.run,"catalog.candidate.json","catalog.review.json",expected)

    def test_publish_cannot_rewrite_old_approved_expectation(self):
        self.data["requirements"][0]["source_refs"]=["S3"]
        expected=self.publication()
        with self.assertRaises(ValueError):
            r.publish(self.root,self.run,"catalog.candidate.json","catalog.review.json",expected)

    def test_publish_cannot_drop_old_asset(self):
        self.data["features"][0]["asset_ids"]=[]
        self.data["assets"]=[]
        expected=self.publication()
        with self.assertRaises(ValueError):
            r.publish(self.root,self.run,"catalog.candidate.json","catalog.review.json",expected)

    def test_publish_after_freeze_rejected(self):
        expected=self.publication()
        r.write_new(self.run/"freeze.json",{})
        with self.assertRaises(ValueError):
            r.publish(self.root,self.run,"catalog.candidate.json","catalog.review.json",expected)

    def request(self,new,action="driver_only",obligations=None,path=None):
        target=path or self.test
        dest=self.root/target
        candidate=self.run/"asset.candidate.txt"
        candidate.write_bytes(new.encode())
        request={"schema_version":1,"id":"change1","path":target,"action":action,
                 "baseline_run":"baseline","before_sha256":r.digest(dest) if dest.is_file() else None,
                 "candidate":candidate.name,"candidate_sha256":r.digest(candidate),
                 "catalog_sha256":r.catalog_hash(self.root),"scope":"release","obligations":obligations or ["R1","R2"]}
        r.write_new(self.run/"asset.request.json",request)
        evidence=self.run/"asset-review.md"
        evidence.write_text("Synthetic reviewer checked actual assertion and operation.",encoding="utf-8")
        review={"schema_version":1,"request_sha256":r.digest(self.run/"asset.request.json"),
                "reviewer":"synthetic reviewer","provenance":"synthetic test","decision":"APPROVED",
                "reason":"reviewed changes", "evidence":evidence.name,"evidence_sha256":r.digest(evidence),
                "assertions_reviewed":True,"coverage_reviewed":True,"operation_reviewed":True}
        if action=="approved_change":
            review["assertion_changes"]=[{"source_id":"T","old_obligations":["R1"],
                 "new_obligations":["R3"],"new_start_line":2,"new_end_line":2,"reason":"synthetic revised price"}]
        r.write_new(self.run/"asset.review.json",review)

    def apply(self):
        return a.apply(self.root,self.run,"asset.request.json","asset.review.json")

    def test_driver_sync_keeps_assertion(self):
        self.request(self.old.replace("'old'","'new'"))
        result=self.apply()
        self.assertEqual(result["status"],"APPLIED_UNVERIFIED")
        self.assertIn("toBe(100)",(self.root/self.test).read_text())
        self.assertTrue((self.run/"asset-change-change1.json").is_file())
        self.assertFalse((self.run/"asset-pending-change1.json").exists())

    def test_driver_weakening_rejected(self):
        self.request(self.old.replace("toBe(100)","toBeDefined()"))
        with self.assertRaises(ValueError):
            self.apply()
        self.assertEqual((self.root/self.test).read_text(),self.old)

    def test_new_skip_rejected(self):
        self.request(self.old+"test.skip('x',()=>{});\n")
        with self.assertRaises(ValueError):
            self.apply()

    def test_dirty_user_test_not_overwritten(self):
        self.request(self.old.replace("'old'","'new'"))
        self.put(self.test,self.old+"// user edit\n")
        with self.assertRaises(ValueError):
            self.apply()
        self.assertIn("user edit",(self.root/self.test).read_text())

    def test_business_source_path_rejected(self):
        self.request("changed\n",path="src/Quote.java")
        with self.assertRaises(ValueError):
            self.apply()

    def test_approved_rule_change_can_sync(self):
        self.data["requirements"].append(self.req("R3","price","PENDING_IMPLEMENTATION","S3",
                                                [{"kind":"supersedes","target":"R1"}]))
        self.data["features"][0]["requirements"].append("R3")
        self.save_catalog()
        self.request(self.old.replace("100","90"),"approved_change",["R2","R3"])
        self.assertEqual(self.apply()["status"],"APPLIED_UNVERIFIED")
        self.assertIn("toBe(90)",(self.root/self.test).read_text())

    def test_approved_change_cannot_drop_rule(self):
        self.request(self.old.replace("100","90"),"approved_change",["R2"])
        with self.assertRaises(ValueError):
            self.apply()

    def test_new_test_exclusive_create(self):
        self.request("test('new',()=>{});\n","new_test",["R1"],"tests/new.spec.ts")
        self.assertEqual(self.apply()["status"],"APPLIED_UNVERIFIED")
        self.assertTrue((self.root/"tests/new.spec.ts").is_file())

    def test_interrupted_asset_attempt_preserved(self):
        self.request(self.old.replace("'old'","'new'"))
        with patch.object(r,"atomic_bytes",side_effect=OSError("synthetic disk failure")):
            with self.assertRaises(OSError):
                self.apply()
        self.assertTrue((self.run/"asset-pending-change1.json").is_file())
        self.assertEqual((self.root/self.test).read_text(),self.old)
        with self.assertRaises(ValueError):
            a.binding(self.root,self.run,{})

    def make_plan(self):
        plan={"target":"quote","baseline":self.base,"environment":"synthetic",
              "requirements":{"R1":[{"job":"api","case":"Demo::works"}],
                              "R2":[{"job":"api","case":"Demo::works"}]},
              "scenarios":{"S":[{"job":"api","case":"Demo::works"}]},
              "regressions":{key:[{"job":"api","case":"Demo::works"}] for key in ("G","feature:F1","feature:F2","feature:F3")},
              "asset_execution":{"TC":{"path":self.test,"job":"api","case":"Demo::works"}},
              "browser":{"required":False,"reason":"synthetic non-Web fixture"},"metrics":{},
              "jobs":[{"id":"api","cwd":".","timeout":30,"junit":"api.xml",
                       "argv":[sys.executable,"-c","from pathlib import Path; Path("+repr(str(self.run/"api.xml"))+
                               ").write_text('<testsuite><testcase classname=\"Demo\" name=\"works\"/></testsuite>',encoding='utf-8')"]}]}
        self.plan=plan
        return plan

    def bind(self,plan):
        approve_fixture_quality(self.run,plan)
        evidence=self.run/"scope-evidence.md"
        evidence.write_text("Synthetic scope review only",encoding="utf-8")
        spec={"schema_version":1,"mode":"catalog","catalog_sha256":r.catalog_hash(self.root),
              "scope":"release","view":"target","feature_ids":["F1","F2","F3"],"requirement_ids":["R1","R2"],
              "review":"scope.review.json","extra_inputs":["local.json"],"asset_records":[]}
        review={key:spec[key] for key in ("schema_version","mode","catalog_sha256","scope","view",
                     "feature_ids","requirement_ids","extra_inputs","asset_records")}
        review.update(decision="APPROVED",reviewer="synthetic reviewer",provenance="synthetic scope review",
                      unknowns_reviewed=True,scope_complete=True,reason="synthetic scope",
                      evidence=evidence.name,evidence_sha256=r.digest(evidence),
                      extra_input_sha256={"local.json":r.digest(self.root/"local.json")})
        facts=sc.facts(self.root,plan,spec,self.model())
        r.write_new(self.run/"scope.facts.json",facts)
        review["scope_facts_sha256"]=r.digest(self.run/"scope.facts.json")
        review["test_change_reviews"]=[]
        r.write_new(self.run/"scope.review.json",review)
        spec["review_sha256"]=r.digest(self.run/"scope.review.json")
        plan["knowledge_binding"]=spec
        return spec

    def test_managed_reuse_after_same_content_commit(self):
        # Actual changed implementation bytes are reviewed before freeze. The
        # original module fixture deliberately has synthetic review/JUnit.
        self.put("src/Quote.java","class Quote { int amount=100; }\n")
        self.data["sources"]=[self.src("I1","implementation","src/Quote.java",1) if x["id"]=="I1" else x for x in self.data["sources"]]
        self.save_catalog()
        self.freeze_fixture()
        result=self.cli("run","--job","api")
        self.assertEqual(result.returncode,0,result.stderr)
        result=self.cli("gate")
        self.assertEqual(result.returncode,0,result.stderr)
        old=(self.run/"gate.json").read_bytes()
        self.git("add",".")
        self.git("commit","-qm","same reviewed bytes")
        result=self.cli("reuse-check")
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(json.loads(result.stdout)["status"],"REUSE_CANDIDATE")
        self.assertEqual((self.run/"gate.json").read_bytes(),old)
        # The original strict gate is not valid as a new execution.
        self.assertEqual(self.cli("gate").returncode,2)
        self.put("local.json","different ignored configuration")
        self.assertEqual(self.cli("reuse-check").returncode,2)

    def test_managed_reuse_rejects_changed_content_and_new_scope(self):
        self.freeze_fixture()
        self.assertEqual(self.cli("run","--job","api").returncode,0)
        self.assertEqual(self.cli("gate").returncode,0)
        self.put("new.java","class NewScope {}")
        self.git("add",".")
        self.git("commit","-qm","new scope")
        self.assertEqual(self.cli("reuse-check").returncode,2)

    def test_catalog_requires_binding(self):
        with self.assertRaises(ValueError):
            a.binding(self.root,self.run,self.make_plan())

    def test_tracked_managed_catalog_deletion_cannot_fall_back(self):
        (self.root/k.CATALOG).unlink()
        with self.assertRaisesRegex(ValueError,"managed catalog missing from worktree"):
            a.binding(self.root,self.run,self.make_plan())

    def test_unsupported_managed_catalog_version_is_rejected(self):
        self.data["schema_version"]=2
        self.save_catalog()
        with self.assertRaisesRegex(ValueError,"unsupported catalog version"):
            self.model()

    def test_binding_binds_ignored_file(self):
        plan=self.make_plan()
        self.bind(plan)
        one=a.binding(self.root,self.run,plan)
        self.put("local.json","different")
        self.assertIn("local.json",one["sources"])
        with self.assertRaises(ValueError):
            a.binding(self.root,self.run,plan)

    def test_binding_rejects_missing_obligation(self):
        plan=self.make_plan()
        self.bind(plan)
        plan["requirements"].pop("R2")
        with self.assertRaises(ValueError):
            a.binding(self.root,self.run,plan)

    def test_binding_stale_catalog_rejected(self):
        plan=self.make_plan()
        self.bind(plan)
        self.put("src/Quote.java","different")
        with self.assertRaises(ValueError):
            a.binding(self.root,self.run,plan)

    def test_scope_review_tampered_rejected(self):
        plan=self.make_plan()
        self.bind(plan)
        (self.run/"scope-evidence.md").write_text("changed",encoding="utf-8")
        with self.assertRaises(ValueError):
            a.binding(self.root,self.run,plan)

    def cli(self,action,*extra):
        return subprocess.run([sys.executable,verify.__file__,action,"--root",str(self.root),
                                "--run-id",self.run.name,*extra],capture_output=True,encoding="utf-8",
                              env=os.environ|{"PYTHONIOENCODING":"utf-8"})

    def freeze_fixture(self):
        plan=self.make_plan()
        self.bind(plan)
        # Existing design fixture, not independent approval. Native program still checks original schema.
        prepare_design(self.root,self.run,plan,"specs/quote/spec.md")
        r.write_new(self.run/"plan.json",plan)
        review=dict.fromkeys(verify.CHECKS,True)
        review.update(blocking_defects=0,high_security_defects=0,design_evidence="design.md",review_evidence="review.md",
                       reviewer="fixture-final-reviewer",provenance="SYNTHETIC separate post-execution review fixture")
        r.write_new(self.run/"review.json",review)
        for name in ("design.md","review.md"):
            (self.run/name).write_text("Synthetic evidence only",encoding="utf-8")
        p=self.cli("freeze")
        self.assertEqual(p.returncode,0,p.stderr)

    def test_bound_gate_positive(self):
        self.freeze_fixture()
        p=self.cli("run","--job","api")
        self.assertEqual(p.returncode,0,p.stderr)
        p=self.cli("gate")
        self.assertEqual(p.returncode,0,p.stderr)
        self.assertEqual(json.loads(p.stdout)["status"],"PASS")
        self.assertIn("knowledge_binding",json.loads(p.stdout))

    def test_ignored_input_change_after_freeze_blocks_run(self):
        self.freeze_fixture()
        self.put("local.json","different")
        p=self.cli("run","--job","api")
        self.assertEqual(p.returncode,2,p.stderr)
        self.assertFalse((self.run/"api.result.json").exists())

    def test_catalog_change_after_freeze_blocks_gate(self):
        self.freeze_fixture()
        self.assertEqual(self.cli("run","--job","api").returncode,0)
        self.data["features"][0]["name"]="changed"
        self.save_catalog()
        self.assertEqual(self.cli("gate").returncode,2)
        self.assertFalse((self.run/"gate.json").exists())


if __name__=="__main__":
    unittest.main()
