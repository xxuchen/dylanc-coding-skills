"""Actual localhost UI + SQLite lifecycle; deterministic CI review is not customer acceptance."""
import html
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import sqlite3
from contextlib import closing
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from manual import Manual, atomic, jbytes, sha
from manual_assets import asset_name
from capture import run
from operation_review import CHECKS
from delivery_review import CHECKS as DELIVERY_CHECKS, review, check

class App(BaseHTTPRequestHandler):
    def reply(self,code,body,cookie=None):
        data=body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type","text/html; charset=utf-8")
        self.send_header("Content-Length",str(len(data)))
        if cookie:
            self.send_header("Set-Cookie",cookie+"; Path=/; HttpOnly; SameSite=Lax")
        self.end_headers()
        self.wfile.write(data)
    def role(self):
        return self.headers.get("Cookie","").strip()
    def do_GET(self):
        path=urlsplit(self.path).path
        if path in ("/demo-customer","/demo-admin"):
            # Disposable demonstration roles only, not a production authentication example.
            role=path.split("-")[-1]
            self.reply(200,'<h1>Demo '+role+'</h1>',"role="+role)
        elif path=="/orders" and self.role()=="role=customer":
            ui=json.loads(self.server.ui.read_text(encoding="utf-8"))
            field='<input id="reference" name="reference" required>' if ui["reference"] else ""
            self.reply(200,'<h1>Orders</h1><form method="post" action="/orders">'
                       '<input id="item" name="item" required>'+field+
                       '<button id="submit">'+html.escape(ui["label"])+'</button></form>')
        elif path=="/admin" and self.role()=="role=admin":
            with closing(sqlite3.connect(self.server.db)) as db:
                count=db.execute("select count(*) from orders").fetchone()[0]
            self.reply(200,'<h1>Admin orders</h1><p id="count">'+str(count)+'</p>')
        else:
            self.reply(403,"<h1>Forbidden</h1>")
    def do_POST(self):
        if self.path!="/orders" or self.role()!="role=customer":
            self.reply(403,"<h1>Forbidden</h1>")
            return
        values=parse_qs(self.rfile.read(int(self.headers["Content-Length"])).decode())
        ui=json.loads(self.server.ui.read_text(encoding="utf-8"))
        item=values.get("item",[""])[0]
        ref=values.get("reference",[""])[0]
        if not item or (ui["reference"] and not ref):
            self.reply(400,"<p id='result'>Invalid</p>")
            return
        with closing(sqlite3.connect(self.server.db)) as db:
            db.execute("insert into orders(item,reference) values(?,?)",(item,ref))
            db.commit()
        self.reply(200,"<p id='result'>"+html.escape(ui["result"])+"</p>")
    def log_message(self,*args):
        pass

class Lifecycle(unittest.TestCase):
    def test_first_generation_and_incremental_change(self):
        with tempfile.TemporaryDirectory(prefix="manual-lifecycle-") as tmp:
            root=Path(tmp).resolve()
            home=root/"home"
            home.mkdir()
            with patch.object(Path,"home",return_value=home):
                def git(*args):
                    subprocess.run(["git","-C",str(root),*args],check=True,capture_output=True)
                git("init","-q")
                git("config","user.email","fixture@example.invalid")
                git("config","user.name","Fixture")
                # The exact serving implementation is included in the source fingerprint.
                (root/"fixture-app.py").write_bytes(Path(__file__).read_bytes())
                ui=root/"ui.json"
                atomic(ui,jbytes({"reference":False,"label":"Save","result":"Saved"}))
                git("add","fixture-app.py","ui.json")
                git("commit","-qm","first UI")
                m=Manual(root)
                m.init()
                db=m.meta/"fixture.sqlite"
                with closing(sqlite3.connect(db)) as conn:
                    conn.execute("create table orders(item text,reference text)")
                    conn.commit()
                server=ThreadingHTTPServer(("127.0.0.1",0),App)
                server.ui,server.db=ui,db
                thread=threading.Thread(target=server.serve_forever,daemon=True)
                thread.start()
                try:
                    base="http://127.0.0.1:"+str(server.server_port)
                    proof=m.meta/"fixture-review.md"
                    proof.write_text("SYNTHETIC fixture review, not actual customer or Agent acceptance.",encoding="utf-8")
                    protected="<!-- manual:human customer-note -->\nRetain this customer note.\n<!-- /manual:human customer-note -->\n"
                    def capture(run_id,role,steps):
                        report=run(m,{"run_id":run_id,"role":role,"locale":"en-US","base_url":base,
                                      "non_production_reviewed":True,"steps":steps})
                        self.assertEqual("PASS_PENDING_VISUAL_REVIEW",report["status"],report)
                        image=(root/report["screenshots"][0]["path"]).read_bytes()
                        return image,asset_name(image,".png"),m.meta/"runs"/run_id/"capture.json"
                    def customer_steps(version):
                        steps=[{"id":"login","action":"goto","path":"/demo-customer"},
                               {"id":"open","action":"goto","path":"/orders"},
                               {"id":"item","action":"fill","selector":"#item","value":"Demo item"}]
                        if version==2:
                            steps.append({"id":"reference","action":"fill","selector":"#reference","value":"DEMO-2"})
                        steps.extend([{"id":"submit","action":"click","selector":"#submit"},
                                      {"id":"result","action":"expect_text","selector":"#result",
                                       "text":"Submitted" if version==2 else "Saved"},
                                      {"id":"shot","action":"screenshot","privacy_reviewed_plan":True}])
                        return steps
                    def admin_steps(count):
                        return [{"id":"login","action":"goto","path":"/demo-admin"},
                                {"id":"open","action":"goto","path":"/admin"},
                                {"id":"result","action":"expect_text","selector":"#count","text":str(count)},
                                {"id":"shot","action":"screenshot","privacy_reviewed_plan":True}]
                    def entry(role,version):
                        return dict(module="orders" if role=="customer" else "admin",title="Orders",
                                    role=role,lang="en-US",specs=["fixture-orders"],routes=["/orders" if role=="customer" else "/admin"],
                                    version=str(version),release=str(version),code_ref="fixture-"+str(version))
                    def evidence(ident,runfile,actions,asset):
                        registered=m.select(ids=[ident])[ident]
                        relative=runfile.relative_to(root).as_posix()
                        ev=dict(id=ident,status="PASS",reviewed=True,source_sha256=registered["sha256"],
                                snapshot=m.snapshot(),code_ref=registered["code_ref"],
                                asset_hashes={asset:sha((m.root/asset).read_bytes())},
                                runtime_evidence=[{"path":relative,"sha256":sha(runfile.read_bytes())}],
                                operation_review={"approved":True,"reviewer":"synthetic-fixture",
                                    "checks":dict.fromkeys(CHECKS,"PASS"),"review_path":proof.relative_to(root).as_posix(),
                                    "review_sha256":sha(proof.read_bytes()),
                                    "operations":[{"id":"order-operation","manual_step":"Perform the described fixture action",
                                        "kind":"capture","capture":relative,"action_steps":actions,
                                        "assertion_steps":["result"],"screenshot_steps":["shot"]}]})
                        atomic(m.meta/"evidence"/(ident+".json"),jbytes(ev))
                    def export_review(ids):
                        selected=m.select(ids=ids)
                        self.assertEqual("PASS",m.report(selected)["semantic_status"])
                        output=m.export(selected,"md")
                        self.assertEqual("EXPORTED_PENDING_RENDER_REVIEW",output["status"],output)
                        manifest=root/output["manifest"]
                        plan=dict(approved=True,reviewer="synthetic-fixture",manifest=output["manifest"],
                                  manifest_sha256=sha(manifest.read_bytes()),
                                  checks={k:{"status":"NOT_APPLICABLE" if k=="page_furniture" else "PASS",
                                             "note":"Synthetic fixture review","evidence_path":proof.relative_to(root).as_posix(),
                                             "sha256":sha(proof.read_bytes())} for k in DELIVERY_CHECKS})
                        self.assertEqual("REVIEWED_PENDING_HANDOFF",review(m,plan)["status"])
                        self.assertEqual("REVIEWED_PENDING_HANDOFF",check(m,output["manifest"])["status"])
                        return output
                    first,old_asset,old_run=capture("first-order","customer",customer_steps(1))
                    admin,admin_asset,admin_run=capture("first-admin","admin",admin_steps(1))
                    m.apply({"changes":[
                        dict(id="customer-order",action="add",entry=entry("customer",1),
                             markdown="# Create order\n\nEnter an item and click Save.\n\n![Result]("+old_asset+")\n\n"+protected),
                        dict(id="admin-order",action="add",entry=entry("admin",1),
                             markdown="# Review orders\n\nOpen the admin list.\n\n![List]("+admin_asset+")\n")]},
                        assets={old_asset:first,admin_asset:admin})
                    evidence("customer-order",old_run,["item","submit"],old_asset)
                    evidence("admin-order",admin_run,["open"],admin_asset)
                    first_export=export_review(["customer-order","admin-order"])
                    admin_path=m.root/"chapters/admin-order.md"
                    admin_original=admin_path.read_bytes()
                    customer=m.root/"chapters/customer-order.md"
                    previous=sha(customer.read_bytes())
                    # Real source change, then actual UI + DB operation at the new snapshot.
                    atomic(ui,jbytes({"reference":True,"label":"Submit order","result":"Submitted"}))
                    self.assertEqual("BLOCKED",m.verify(m.select())[0]["status"])
                    with self.assertRaises(ValueError):
                        check(m,first_export["manifest"])
                    current,new_asset,new_run=capture("updated-order","customer",customer_steps(2))
                    self.assertNotEqual(old_asset,new_asset)
                    change=dict(id="customer-order",action="update",expected_sha256=previous,
                                entry=entry("customer",2),
                                markdown="# Create order\n\nEnter an item and reference. Click Submit order.\n\n![Result]("+new_asset+")\n\n"+protected)
                    self.assertEqual("APPLIED",m.apply({"changes":[change]},assets={new_asset:current})["status"])
                    self.assertEqual(admin_original,admin_path.read_bytes())
                    self.assertIn(protected,customer.read_text(encoding="utf-8"))
                    self.assertEqual(first,(m.root/old_asset).read_bytes())
                    evidence("customer-order",new_run,["item","reference","submit"],new_asset)
                    self.assertEqual("BLOCKED",m.verify(m.select())[0]["status"])
                    updated=export_review(["customer-order"])
                    text=(Path(updated["path"])/"manual.md").read_text(encoding="utf-8")
                    self.assertIn("Click Submit order",text)
                    self.assertNotIn("click Save",text)
                    self.assertNotIn("Review orders",text)
                    with closing(sqlite3.connect(db)) as conn:
                        self.assertEqual([("Demo item",""),("Demo item","DEMO-2")],
                                         conn.execute("select item,reference from orders order by rowid").fetchall())
                    # Server-side negative permission assertion via real HTTP.
                    from urllib.request import Request,urlopen
                    from urllib.error import HTTPError
                    with self.assertRaises(HTTPError) as denied:
                        urlopen(Request(base+"/admin",headers={"Cookie":"role=customer"}),timeout=5)
                    self.assertEqual(403,denied.exception.code)
                finally:
                    server.shutdown()
                    server.server_close()
                    thread.join()

if __name__=="__main__":
    unittest.main()
