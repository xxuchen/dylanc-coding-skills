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
from manual import Manual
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
                m=Manual(root)
                m.init()
                server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
                thread=threading.Thread(target=server.serve_forever,daemon=True)
                thread.start()
                try:
                    m.cfg["runtime"]={"base_url":"http://127.0.0.1:"+str(server.server_port),
                                      "accounts":{"customer":{"username_env":"MANUAL_DEMO_USER"}}}
                    m.cfg["mask_selectors"]=["#private"]
                    m.cfg["mask_text_patterns"]=[r"DEMO-\\d+"]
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
