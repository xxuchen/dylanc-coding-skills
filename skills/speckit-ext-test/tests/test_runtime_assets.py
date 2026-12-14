import json
from pathlib import Path
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
import zipfile
import test_runtime
import runtime_assets as a
import reconcile as r


class BuildEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.f=test_runtime.RuntimeTests("test_real_owned_process_job_gate_cleanup")
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.root=self.f.root
        self.asset=self.root/"dist"/"assets"/"main.js"
        self.asset.parent.mkdir(parents=True)
        self.asset.write_bytes(b"console.log('current build');")
        (self.root/"package.json").write_text(json.dumps({"dependencies":{"vue":"3"},"scripts":{"build":"vite build"}}),encoding="utf-8")
        (self.root/"pom.xml").write_text("<project/>",encoding="utf-8")
        self.jar=self.root/"target"/"app.jar"
        self.jar.parent.mkdir()
        self.commit=r.head(self.root)
        with zipfile.ZipFile(self.jar,"w") as z:
            z.writestr("BOOT-INF/classes/git.properties","git.commit.id="+self.commit+"\n")
        self.body=self.asset.read_bytes()
        self.info=self.commit
        owner=self
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path=="/info":
                    data=json.dumps({"git":{"commit":{"id":owner.info}}}).encode()
                    kind="application/json"
                else:
                    data=owner.body
                    kind="application/javascript"
                self.send_response(200)
                self.send_header("Content-Type",kind)
                self.end_headers()
                self.wfile.write(data)
            def log_message(self,*args):
                pass
        server=HTTPServer(("127.0.0.1",0),Handler)
        t=threading.Thread(target=server.serve_forever,daemon=True)
        t.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.url="http://127.0.0.1:"+str(server.server_port)
        self.checks=[{"id":"vue","kind":"served_bytes","url":self.url+"/main.js",
                      "artifact":self.asset.relative_to(self.root).as_posix(),"artifact_sha256":r.digest(self.asset)},
                     {"id":"spring","kind":"spring_git","url":self.url+"/info",
                      "artifact":self.jar.relative_to(self.root).as_posix(),"artifact_sha256":r.digest(self.jar),
                      "git_commit":self.commit}]

    def test_discovery_never_grants_runtime_identity(self):
        result=a.inspect(self.root)
        self.assertEqual(result["identity"],"UNVERIFIED")
        self.assertEqual(len(result["modules"]),2)

    def test_actual_served_asset_and_jar_commit(self):
        rows=a.validate(self.root,self.checks)
        result=a.observe(rows)
        a.validate_observation(rows,result)
        self.assertEqual(set(result),{"vue","spring"})

    def test_old_served_bundle_rejected(self):
        self.body=b"old build"
        with self.assertRaises(ValueError):
            a.observe(a.validate(self.root,self.checks))

    def test_old_spring_metadata_rejected(self):
        self.info="0"*40
        with self.assertRaises(ValueError):
            a.observe(a.validate(self.root,self.checks))

    def test_modified_local_build_rejected(self):
        self.asset.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            a.validate(self.root,self.checks)


if __name__=="__main__":
    unittest.main()
