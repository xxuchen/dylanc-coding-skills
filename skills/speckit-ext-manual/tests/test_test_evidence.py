"""Compatibility mechanics; never claim these fixtures are real customer acceptance."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import manual
import test_evidence as te

class BindingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        home = self.root/"home"
        home.mkdir()
        p = patch.object(Path,"home",return_value=home)
        p.start()
        self.addCleanup(p.stop)
        for args in (["init","-q"],["config","user.email","fixture@example.invalid"],
                     ["config","user.name","Fixture"]):
            self.git(*args)
        (self.root/"app.txt").write_text("original",encoding="utf-8")
        self.git("add","app.txt")
        self.git("commit","-qm","initial")
        self.m = manual.Manual(self.root)
        # Synthetic gate-plumbing fixtures are not semantic acceptance.
        self.m.cfg["require_operation_review"]=False
        with patch.object(manual,"inventory",return_value={}):
            self.m.init()
        self.run = self.root/te.RUNS/"run-1"
        self.run.mkdir(parents=True)

    def git(self,*args):
        subprocess.run(["git","-C",str(self.root),*args],check=True,capture_output=True)

    def put(self,name,value):
        manual.atomic(self.run/name,manual.jbytes(value))

    def fixture(self, status="PASS"):
        snap = te.snapshot(self.root)
        ref = [{"job":"api","case":"Demo::works"}]
        plan = {"target":"order","requirements":{"FR":ref},"scenarios":{"SC":ref},
                "regressions":{},"jobs":[{"id":"api","junit":"api.xml","artifacts":[]}],
                "browser":{"required":False,"reason":"fixture"}}
        self.put("plan.json",plan)
        for f in (*te.DESIGN,"design.md","review.md","api.log","api.xml"):
            (self.run/f).write_text("synthetic fixture "+f,encoding="utf-8")
        (self.run/"api.xml").write_text('<testsuite tests="1"><testcase classname="Demo" name="works"/></testsuite>',encoding="utf-8")
        design = {f:te.digest(self.run/f) for f in te.DESIGN}
        sources = {"app.txt":te.digest(self.root/"app.txt")}
        seal = {"snapshot":snap,"plan_sha256":te.digest(self.run/"plan.json"),"frozen_at":"2026-01-01T00:00:00+00:00",
                "design_sha256":design,"design_source_sha256":sources,"test_design":{"fixture":True}}
        self.put("freeze.json",seal)
        review = dict.fromkeys(te.REVIEWS,True)
        review.update(blocking_defects=0,high_security_defects=0,design_evidence="design.md",review_evidence="review.md")
        self.put("review.json",review)
        rec = {"job":"api","snapshot":snap,"plan_sha256":seal["plan_sha256"],
               "source_unchanged":True,"exit_code":0,"execution_error":None,
               "artifacts":{f:te.digest(self.run/f) for f in ("api.log","api.xml")}}
        self.put("api.result.json",rec)
        gate = dict(seal,status=status,target="order",failures=[],blocked=[],evaluated_at="2026-01-01T00:01:00+00:00",
                    counts={k:{"passed":n,"total":n} for k,n in
                            (("requirements",1),("scenarios",1),("regressions",0),("jobs",1),("browser",0))},
                    job_statuses={"api":"PASS"},browser_cases=[],
                    input_hashes={f:te.digest(self.run/f) for f in
                                  ("api.result.json","review.json","design.md","review.md")})
        self.put("gate.json",gate)

    def test_binding_survives_only_manual_changes(self):
        self.fixture()
        receipt=te.bind(self.m,"run-1","order")
        self.assertEqual("BOUND_TEST_PASS",receipt["status"])
        (self.m.root/"chapters"/"generated.md").write_text("# Generated",encoding="utf-8")
        self.git("add","docs/manuals/chapters/generated.md")
        self.assertNotEqual(receipt["test_snapshot"],te.snapshot(self.root))
        self.assertEqual(receipt,te.check(self.m,"run-1","order"))
        (self.root/"app.txt").write_text("changed",encoding="utf-8")
        with self.assertRaises(ValueError):
            te.check(self.m,"run-1","order")

    def test_no_binding_after_stale_test_or_wrong_scope(self):
        self.fixture()
        with self.assertRaises(ValueError):
            te.bind(self.m,"run-1","other")
        (self.root/"app.txt").write_text("changed",encoding="utf-8")
        with self.assertRaises(ValueError):
            te.bind(self.m,"run-1","order")

    def test_failed_or_blocked_gate(self):
        for status in ("FAIL","BLOCKED"):
            self.fixture(status)
            with self.assertRaises(ValueError):
                te.bind(self.m,"run-1","order")
        self.assertFalse(te.receipt_path(self.m,"run-1").exists())

    def test_tampered_native_report_and_config(self):
        self.fixture()
        te.bind(self.m,"run-1","order")
        path=self.run/"api.xml"
        original=path.read_bytes()
        path.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            te.check(self.m,"run-1","order")
        path.write_bytes(original)
        self.m.cfg_path.write_text("{}",encoding="utf-8")
        with self.assertRaises(ValueError):
            te.check(self.m,"run-1","order")

    def test_manual_export_requires_matching_bound_scope(self):
        self.fixture()
        te.bind(self.m,"run-1","order")
        entry = dict(module="order",title="Order",role="customer",lang="en",specs=["001"],
                     routes=["/orders"],version="1",release="1",code_ref="fixture")
        self.m.apply({"changes":[{"id":"order","action":"add","entry":entry,"markdown":"# Order\nClick."}]})
        selected=self.m.select()
        proof=self.m.meta/"trace.txt"
        proof.write_text("synthetic manual proof",encoding="utf-8")
        ev=dict(id="order",status="PASS",reviewed=True,source_sha256=selected["order"]["sha256"],
                snapshot=self.m.snapshot(),code_ref="fixture",asset_hashes={},
                runtime_evidence=[{"path":proof.relative_to(self.root).as_posix(),"sha256":te.digest(proof)}])
        path=self.m.meta/"evidence/order.json"
        manual.atomic(path,manual.jbytes(ev))
        self.assertEqual("BLOCKED",self.m.export(selected,"md",test_scope=("run-1","order"))["status"])
        ev["test_binding"]={"run_id":"run-1","target":"order","sha256":te.digest(te.receipt_path(self.m,"run-1"))}
        manual.atomic(path,manual.jbytes(ev))
        self.assertEqual("BLOCKED",self.m.export(selected,"md",test_scope=("run-1","other"))["status"])
        self.assertEqual("EXPORTED_PENDING_RENDER_REVIEW",self.m.export(selected,"md",test_scope=("run-1","order"))["status"])

    def test_v2_environment_discovery_is_read_only(self):
        from capture import resolve_base
        config = self.root/".specify/verification/config.json"
        config.parent.mkdir(parents=True,exist_ok=True)
        value={"version":2,"environment":{"mode":"development","frontend_url":"http://localhost:8080"}}
        manual.atomic(config,manual.jbytes(value))
        before=config.read_bytes()
        self.assertEqual("http://localhost:8080",resolve_base(self.m,{}))
        self.assertEqual(before,config.read_bytes())
        value["environment"]["mode"]="production"
        manual.atomic(config,manual.jbytes(value))
        with self.assertRaises(ValueError):
            resolve_base(self.m,{})

    def test_native_operation_mapping(self):
        from operation_review import check,CHECKS
        self.fixture()
        te.bind(self.m,"run-1","order")
        proof=self.m.meta/"native-review.txt"
        proof.write_text("Synthetic operation review fixture",encoding="utf-8")
        entry={"role":"operator","lang":"en"}
        ev={"test_binding":{"run_id":"run-1","target":"order","sha256":te.digest(te.receipt_path(self.m,"run-1"))},
            "runtime_evidence":[],
            "operation_review":{"approved":True,"reviewer":"fixture-reviewer",
            "checks":dict.fromkeys(CHECKS,"PASS"),"review_path":proof.relative_to(self.root).as_posix(),
            "review_sha256":te.digest(proof),"operations":[{"id":"native","manual_step":"Run command",
            "kind":"test-native","scenario_id":"SC","job":"api","case":"Demo::works","role_locale_reviewed":True}]}}
        self.assertEqual("PASS",check(self.m,entry,ev,self.m.snapshot())["status"])
        op=ev["operation_review"]["operations"][0]
        op["case"]="Demo::missing"
        with self.assertRaises(ValueError):
            check(self.m,entry,ev,self.m.snapshot())
        op["case"]="Demo::works"
        op["role_locale_reviewed"]=False
        with self.assertRaises(ValueError):
            check(self.m,entry,ev,self.m.snapshot())

    def test_cli_bind_does_not_write_log_before_exact_snapshot(self):
        self.fixture()
        self.assertEqual(0,manual.main(["--project",str(self.root),"test-bind","--run-id","run-1","--target","order"]))
        self.assertEqual("BOUND_TEST_PASS",te.check(self.m,"run-1","order")["status"])

    def test_newer_same_target_frozen_run_invalidates_old_pass(self):
        self.fixture()
        te.bind(self.m,"run-1","order")
        later=self.root/te.RUNS/"run-2"
        later.mkdir()
        manual.atomic(later/"plan.json",manual.jbytes({"target":"unrelated"}))
        manual.atomic(later/"freeze.json",manual.jbytes({"frozen_at":"2026-01-01T00:02:00+00:00"}))
        self.assertEqual("BOUND_TEST_PASS",te.check(self.m,"run-1","order")["status"])
        manual.atomic(later/"plan.json",manual.jbytes({"target":"order"}))
        with self.assertRaises(ValueError):
            te.check(self.m,"run-1","order")

    def test_effective_policy_change_invalidates_binding(self):
        self.fixture()
        te.bind(self.m,"run-1","order")
        self.m.cfg["require_human_review"]=True
        with self.assertRaises(ValueError):
            te.check(self.m,"run-1","order")

if __name__ == "__main__":
    unittest.main()
