"""Real subprocess and JUnit execution in a disposable project."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import manual
import native_capture
from operation_review import CHECKS

class NativeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name).resolve()
        subprocess.run(["git","init","-q",str(self.root)],check=True)
        self.m=manual.Manual(self.root)
        with patch.object(manual,"inventory",return_value={}):
            self.m.init()
        self.script=self.root/"demo.py"
        self.script.write_text("import os, pathlib\nassert 2+2==4\npathlib.Path(os.environ['MANUAL_JUNIT_PATH']).write_text('<testsuite tests=\"1\"><testcase classname=\"Demo\" name=\"works\"/></testsuite>',encoding='utf-8')\n",encoding="utf-8")
    def plan(self,run_id="native-1"):
        return {"reviewed":True,"non_production_reviewed":True,"browser_required":False,
                "side_effects_reviewed":True,"credentials_in_argv":False,"run_id":run_id,
                "target":"order","role":"operator","locale":"en","argv":[sys.executable,str(self.script)],
                "cases":["Demo::works"]}
    def test_real_native_report_and_strict_gate(self):
        result=native_capture.run(self.m,self.plan())
        self.assertEqual("PASS_PENDING_REVIEW",result["status"])
        self.assertTrue(result["source_unchanged"])
        entry=dict(module="order",title="Order",role="operator",lang="en",specs=["001"],
                   routes=[],version="1",release="1",code_ref="fixture")
        self.m.apply({"changes":[dict(id="order",action="add",entry=entry,markdown="# Order\nRun the command.")]})
        root=self.m.meta/"native-runs/native-1"
        proof=self.m.meta/"review.txt"
        proof.write_text("Synthetic reviewer for actual disposable native execution",encoding="utf-8")
        files=[root/"native.json",root/"junit.xml"]
        ev=dict(id="order",status="PASS",reviewed=True,source_sha256=self.m.select()["order"]["sha256"],
                snapshot=self.m.snapshot(),code_ref="fixture",asset_hashes={},
                runtime_evidence=[{"path":p.relative_to(self.root).as_posix(),"sha256":manual.sha(p.read_bytes())} for p in files],
                operation_review={"approved":True,"reviewer":"fixture","checks":dict.fromkeys(CHECKS,"PASS"),
                    "review_path":proof.relative_to(self.root).as_posix(),"review_sha256":manual.sha(proof.read_bytes()),
                    "operations":[{"id":"run","manual_step":"Run the command","kind":"native-capture",
                                   "native_report":files[0].relative_to(self.root).as_posix(),"target":"order",
                                   "case":"Demo::works","assertions_reviewed":True}]})
        path=self.m.meta/"evidence/order.json"
        manual.atomic(path,manual.jbytes(ev))
        self.assertEqual("PASS",self.m.report(self.m.select())["semantic_status"])
        from delivery_review import review,check,CHECKS as DELIVERY_CHECKS
        exported=self.m.export(self.m.select(),"md")
        manifest=self.root/exported["manifest"]
        review_plan={"approved":True,"reviewer":"synthetic-render-reviewer",
            "manifest":exported["manifest"],"manifest_sha256":manual.sha(manifest.read_bytes()),
            "checks":{k:{"status":"NOT_APPLICABLE" if k=="page_furniture" else "PASS",
                        "note":"Synthetic fixture review; not real customer acceptance",
                        "evidence_path":proof.relative_to(self.root).as_posix(),
                        "sha256":manual.sha(proof.read_bytes())} for k in DELIVERY_CHECKS}}
        out=Path(exported["path"])/"manual.md"
        original=out.read_bytes()
        out.write_bytes(original+b"changed")
        with self.assertRaises(ValueError):
            review(self.m,review_plan)
        out.write_bytes(original)
        self.assertEqual("REVIEWED_PENDING_HANDOFF",review(self.m,review_plan)["status"])
        self.assertEqual("REVIEWED_PENDING_HANDOFF",check(self.m,exported["manifest"])["status"])
        out.write_bytes(original+b"changed again")
        with self.assertRaises(ValueError):
            check(self.m,exported["manifest"])
        out.write_bytes(original)
        registry=self.m.reg.read_bytes()
        edited=self.m.registry()
        edited["chapters"]["order"]["version"]="2"
        manual.atomic(self.m.reg,manual.jbytes(edited))
        with self.assertRaises(ValueError):
            check(self.m,exported["manifest"])
        manual.atomic(self.m.reg,registry)
        files[1].write_text("changed",encoding="utf-8")
        with self.assertRaises(ValueError):
            check(self.m,exported["manifest"])
        self.assertEqual("BLOCKED",self.m.verify(self.m.select())[0]["status"])
    def test_actual_failure_and_missing_cases(self):
        self.script.write_text("raise SystemExit(7)",encoding="utf-8")
        result=native_capture.run(self.m,self.plan())
        self.assertEqual("FAIL",result["status"])
        self.assertEqual(7,result["exit_code"])
        with self.assertRaises(FileExistsError):
            native_capture.run(self.m,self.plan())
    def test_invalid_junit(self):
        for raw in (b"<testsuite/>",b'<testsuite><testcase name="x"><skipped/></testcase></testsuite>',
                    b'<testsuite><testcase name="x"/><testcase name="x"/></testsuite>'):
            with self.assertRaises(ValueError):
                native_capture.passing_cases(raw)

if __name__=="__main__":
    unittest.main()
