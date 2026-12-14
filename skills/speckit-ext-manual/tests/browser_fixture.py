import contextlib
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
from manual import Manual, sha, atomic, jbytes
from manual_assets import asset_name
from capture import run

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        body=b"""<!doctype html><html><body><h1>Order</h1><input id="name"><span id="private">DEMO PRIVATE</span><span data-sensitive>DEMO SENSITIVE</span><span>Customer code DEMO-12345</span><button id="save" onclick="document.querySelector('#result').textContent='Saved'">Save</button><p id="result"></p></body></html>"""
        self.send_response(200)
        self.send_header("Content-Type","text/html")
        self.send_header("Content-Length",str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def log_message(self,*args):
        pass

class CaptureTests(unittest.TestCase):
    def test_real_browser_and_masked_screenshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            home=root/"home"
            home.mkdir()
            with patch.object(Path,"home",return_value=home):
                subprocess.run(["git","-C",str(root),"init","-q"],check=True)
                m=Manual(root)
                m.init()
                server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
                thread=threading.Thread(target=server.serve_forever,daemon=True)
                thread.start()
                try:
                    m.cfg["runtime"]={"base_url":"http://127.0.0.1:"+str(server.server_port),
                                      "accounts":{"customer":{"username_env":"MANUAL_DEMO_USER"}}}
                    m.cfg["mask_selectors"]=["#private"]
                    m.cfg["mask_text_patterns"]=[r"DEMO-\d+"]
                    plan={"run_id":"browser-fixture",
                          "non_production_reviewed":True,"role":"customer","locale":"en-US",
                          "steps":[{"id":"open","action":"goto","path":"/"},
                                   {"id":"title","action":"expect_text","selector":"h1","text":"Order"},
                                   {"id":"name","action":"fill_account","selector":"#name","field":"username"},
                                   {"id":"save","action":"click","selector":"#save"},
                                   {"id":"result","action":"expect_text","selector":"#result","text":"Saved"},
                                   {"id":"shot","action":"screenshot","masks":[],"privacy_reviewed_plan":True}]}
                    with patch.dict(os.environ, {"MANUAL_DEMO_USER":"Demo"}):
                        report=run(m,plan)
                    self.assertEqual("PASS_PENDING_VISUAL_REVIEW",report["status"])
                    self.assertEqual(6,len(report["steps"]))
                    self.assertEqual(4,report["screenshots"][0]["mask_locator_count"])
                    self.assertTrue((root/report["screenshots"][0]["path"]).read_bytes().startswith(b"\x89PNG"))
                    self.assertEqual("PENDING_VISUAL_REVIEW",report["screenshots"][0]["privacy_status"])
                    # Validate strict operation mapping against this real disposable
                    # browser capture. The reviewer is synthetic, not client acceptance.
                    self.assertTrue(report["source_unchanged"])
                    image=(root/report["screenshots"][0]["path"]).read_bytes()
                    target=asset_name(image,".png")
                    entry=dict(module="order",title="Order",role="customer",lang="en-US",specs=["fixture"],
                               routes=["/"],version="1",release="1",code_ref="fixture")
                    m.apply({"changes":[dict(id="order",action="add",entry=entry,
                            markdown="# Order\nClick Save.\n![Result]("+target+")")]},assets={target:image})
                    registered=m.select()["order"]
                    proof=m.meta/"fixture-review.txt"
                    proof.write_text("Synthetic reviewer for real disposable browser fixture only.",encoding="utf-8")
                    capture_file=m.meta/"runs/browser-fixture/capture.json"
                    capture_rel=capture_file.relative_to(root).as_posix()
                    ev=dict(id="order",status="PASS",reviewed=True,source_sha256=registered["sha256"],
                            snapshot=m.snapshot(),code_ref="fixture",asset_hashes={target:sha(image)},
                            runtime_evidence=[{"path":capture_rel,"sha256":sha(capture_file.read_bytes())}])
                    evidence=m.meta/"evidence/order.json"
                    atomic(evidence,jbytes(ev))
                    self.assertEqual("BLOCKED",m.verify(m.select())[0]["status"])
                    ev["operation_review"]={"approved":True,"reviewer":"synthetic-fixture-reviewer",
                        "checks":{k:"PASS" for k in ("coverage","business_rules","roles","language","privacy","screenshot_alignment")},
                        "review_path":proof.relative_to(root).as_posix(),"review_sha256":sha(proof.read_bytes()),
                        "operations":[{"id":"save","manual_step":"Click Save","kind":"capture","capture":capture_rel,
                                       "action_steps":["save"],"assertion_steps":["result"],"screenshot_steps":["shot"]}]}
                    atomic(evidence,jbytes(ev))
                    self.assertEqual("PASS",m.report(m.select())["semantic_status"])
                    ev["operation_review"]["operations"][0]["assertion_steps"]=["title"]
                    atomic(evidence,jbytes(ev))
                    self.assertEqual("BLOCKED",m.verify(m.select())[0]["status"])
                    ev["operation_review"]["operations"][0]["assertion_steps"]=["save"]
                    atomic(evidence,jbytes(ev))
                    self.assertEqual("BLOCKED",m.verify(m.select())[0]["status"])
                    ev["operation_review"]["operations"][0]["assertion_steps"]=["result"]
                    atomic(evidence,jbytes(ev))
                    self.assertEqual("EVIDENCE_PRESENT",m.verify(m.select())[0]["status"])
                    plan["run_id"]="negative-fixture"
                    plan["steps"][4]["text"]="Incorrect"
                    with patch.dict(os.environ, {"MANUAL_DEMO_USER":"Demo"}):
                        self.assertEqual("FAIL",run(m,plan)["status"])
                finally:
                    server.shutdown()
                    server.server_close()
                    thread.join()
if __name__=="__main__":
    unittest.main()
