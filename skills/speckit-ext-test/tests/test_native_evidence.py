"""Actual native HTTP/SQLite without special application identity endpoint.
Synthetic independent review exercises structural gates only.
"""
import json
from pathlib import Path
import sqlite3
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler,HTTPServer

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import test_verify
from design_fixture import approve_fixture_quality
import runtime
import reconcile as r


class NativeEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.f=test_verify.GateTests("test_pass")
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.root=self.f.root.resolve()
        self.run=self.f.run_dir.resolve()
        self.f.root=self.root
        self.f.run_dir=self.run
        self.f.report=self.run/"api.xml"
        (self.root/".gitignore").write_text(r.RUNS+"/\ndev.db\n",encoding="utf-8")
        self.config=self.root/runtime.CONFIG
        self.config.parent.mkdir(parents=True,exist_ok=True)
        self.config.write_text(json.dumps({"environment":{"mode":"development","name":"fixture"}}),encoding="utf-8")
        self.db=self.root/"dev.db"
        with sqlite3.connect(self.db) as con:
            con.executescript("CREATE TABLE quote(amount INTEGER); INSERT INTO quote VALUES(100);")
        owner=self
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path!="/quote":
                    self.send_error(404)
                    return
                with sqlite3.connect(owner.db) as con:
                    amount=con.execute("SELECT amount FROM quote").fetchone()[0]
                data=json.dumps({"amount":amount}).encode()
                self.send_response(200)
                self.send_header("Content-Type","application/json")
                self.end_headers()
                self.wfile.write(data)
            def log_message(self,*args): pass
        server=HTTPServer(("127.0.0.1",0),Handler)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.url="http://127.0.0.1:"+str(server.server_port)+"/quote"
        self.f.job["artifacts"]=["operation.json"]
        self.f.job["argv"]=[sys.executable,"-c",
            "import urllib.request,json,sqlite3; from pathlib import Path; "
            "data=json.load(urllib.request.urlopen("+repr(self.url)+",timeout=5)); "
            "db=sqlite3.connect('dev.db'); amount=db.execute('select amount from quote').fetchone()[0]; db.close(); "
            "Path("+repr(str(self.run/"operation.json"))+").write_text(json.dumps({'url':"+repr(self.url)+",'api':data,'database_amount':amount}),encoding='utf-8'); "
            "assert data['amount']==amount==100; Path("+repr(str(self.f.report))+").write_text("+repr(self.f.xml)+",encoding='utf-8')"]
        self.f.plan["metrics"]={}
        self.spec={"schema_version":1,"mode":"native","config_sha256":r.digest(self.config),
                   "inputs":{runtime.CONFIG:r.digest(self.config)},
                   "jobs":{"api":{"kind":"service","artifacts":["operation.json"],
                                  "reason":"Actual HTTP and SQLite operation evidence"}},
                   "external_segments":[],"review":"runtime.review.json"}
        self.f.plan["runtime_binding"]=self.spec
        self.prepare()

    def prepare(self):
        approve_fixture_quality(self.run,self.f.plan)
        ev=self.run/"runtime-review.md"
        ev.write_text("Synthetic reviewer inspected existing local test setup and safe targets.",encoding="utf-8")
        review={"schema_version":1,"contract_sha256":runtime.canonical({k:v for k,v in self.spec.items() if k not in {"review","review_sha256"}}),
                "decision":"APPROVED","reviewer":"fixture","provenance":"synthetic",
                "evidence":ev.name,"evidence_sha256":r.digest(ev),"targets_reviewed":True,"side_effects_reviewed":True}
        self.f.put(self.spec["review"],review)
        self.spec["review_sha256"]=r.digest(self.run/self.spec["review"])

    def final_review(self):
        self.f.review["runtime_native"]={"decision":"APPROVED","reviewer":"fixture-final","provenance":"synthetic",
                  "plan_sha256":r.digest(self.run/"plan.json"),"records":{"api":r.digest(self.run/"api.result.json")},
                  "evidence_sha256":r.digest(self.run/"review.md")}
        self.f.put("review.json",self.f.review)

    def test_actual_native_evidence_without_special_endpoint(self):
        self.f.freeze()
        self.f.run_job()
        self.final_review()
        self.f.gate("PASS",0)
        data=r.read_json(self.run/"gate.json")
        self.assertEqual(data["runtime_identity"],"REVIEWED_NATIVE")
        self.assertIn("operation.json",data["input_hashes"])
        self.assertFalse((self.run/"api.target-usage.json").exists())

    def test_no_independent_final_runtime_review_blocks(self):
        self.f.freeze()
        self.f.run_job()
        self.f.gate("BLOCKED",2)

    def test_tampered_native_raw_evidence_blocks(self):
        self.f.freeze()
        self.f.run_job()
        self.final_review()
        (self.run/"operation.json").write_text("{}",encoding="utf-8")
        self.f.gate("BLOCKED",2)

    def test_stale_final_record_binding_blocks(self):
        self.f.freeze()
        self.f.run_job()
        self.final_review()
        self.f.review["runtime_native"]["records"]["api"]="0"*64
        self.f.put("review.json",self.f.review)
        self.f.gate("BLOCKED",2)

    def test_missing_service_evidence_cannot_freeze(self):
        self.spec["jobs"]["api"]["artifacts"]=[]
        self.prepare()
        with self.assertRaisesRegex(ValueError,"raw runtime evidence"):
            runtime.contract(self.root,self.run,self.f.plan)

    def test_explicit_instrumented_policy_preserved(self):
        self.config.write_text(json.dumps({"environment":{"mode":"development"},"runtime_identity_required":True}),encoding="utf-8")
        self.spec["config_sha256"]=r.digest(self.config)
        self.spec["inputs"][runtime.CONFIG]=r.digest(self.config)
        self.prepare()
        with self.assertRaisesRegex(ValueError,"instrumented runtime"):
            runtime.contract(self.root,self.run,self.f.plan)

    def test_native_failure_is_retained_even_without_review(self):
        with sqlite3.connect(self.db) as con:
            con.execute("UPDATE quote SET amount=1")
        self.f.freeze()
        out=self.f.call("run","--job","api")
        self.assertEqual(out.returncode,1,out.stderr)
        self.f.gate("FAIL",1)


if __name__=="__main__":
    unittest.main()
