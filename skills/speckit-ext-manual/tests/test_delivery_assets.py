"""Image import/recovery and delivery template regression fixtures."""
import hashlib
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zlib

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import manual
import manual_assets
import import_manual
import maintenance
import delivery_templates

def png(rgb):
    def chunk(kind,data):
        return struct.pack(">I",len(data))+kind+data+struct.pack(">I",zlib.crc32(kind+data)&0xffffffff)
    return (b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",1,1,8,2,0,0,0))
            +chunk(b"IDAT",zlib.compress(b"\x00"+bytes(rgb)))+chunk(b"IEND",b""))

class DeliveryTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name).resolve()
        home=self.root/"home"
        home.mkdir()
        p=patch.object(Path,"home",return_value=home)
        p.start()
        self.addCleanup(p.stop)
        for args in (["init","-q"],["config","user.email","fixture@example.invalid"],
                     ["config","user.name","Fixture"],["commit","--allow-empty","-qm","init"]):
            self.git(*args)
        self.m=manual.Manual(self.root)
        # Synthetic gate-plumbing fixtures are not semantic acceptance.
        self.m.cfg["require_operation_review"]=False
        with patch.object(manual,"inventory",return_value={}):
            self.m.init()
    def git(self,*args):
        return subprocess.check_output(["git","-C",str(self.root),*args])
    def entry(self):
        return dict(module="order",title="Order",role="customer",lang="en",specs=["001"],
                    routes=["/orders"],version="1",release="1",code_ref="fixture")
    def add(self,ident,text):
        return self.m.apply({"changes":[dict(id=ident,action="add",entry=self.entry(),markdown=text)]})
    def test_image_import_with_review(self):
        source=self.root/"existing.md"
        source.write_text("# Existing\n![Step](image.png)\n",encoding="utf-8")
        raw=png((10,20,30))
        (self.root/"image.png").write_bytes(raw)
        prepared=import_manual.prepare(self.m,source)
        candidate=prepared["image_candidates"]["image.png"]
        draft=Path(prepared["draft"])
        plan=dict(reviewed=True,draft=draft.relative_to(self.m.meta).as_posix(),
                  draft_sha256=manual.sha(draft.read_bytes()),chapters=[
                    dict(id="order",entry=self.entry(),first_line=1,last_line=2)])
        with self.assertRaises(ValueError):
            import_manual.commit_import(self.m,plan)
        plan.update(approved_images={"image.png":candidate["sha256"]},image_privacy_reviewed=True)
        self.assertEqual("APPLIED",import_manual.commit_import(self.m,plan)["status"])
        self.assertEqual(raw,(self.m.root/candidate["target"]).read_bytes())
        self.assertIn(candidate["target"],(self.m.root/"chapters/order.md").read_text(encoding="utf-8"))
        self.assertEqual([],self.m.inspect(self.m.select())[0])
    def test_import_rejects_changed_candidate(self):
        source=self.root/"existing.md"
        source.write_text("# Existing\n![Step](image.png)",encoding="utf-8")
        (self.root/"image.png").write_bytes(png((1,2,3)))
        prepared=import_manual.prepare(self.m,source)
        draft=Path(prepared["draft"])
        c=prepared["image_candidates"]["image.png"]
        (draft.parent/c["path"]).write_bytes(png((4,5,6)))
        plan=dict(reviewed=True,draft=draft.relative_to(self.m.meta).as_posix(),
                  draft_sha256=manual.sha(draft.read_bytes()),approved_images={"image.png":c["sha256"]},
                  image_privacy_reviewed=True,chapters=[dict(id="order",entry=self.entry(),first_line=1,last_line=2)])
        with self.assertRaises(ValueError):
            import_manual.commit_import(self.m,plan)
        self.assertEqual({},self.m.select())
    def test_historic_image_restore_preserves_shared_current_image(self):
        image=self.m.root/"assets"/"step.png"
        first=png((1,2,3))
        image.write_bytes(first)
        self.add("order","# Order\n![Step](assets/step.png)")
        self.git("add","docs/manuals")
        self.git("commit","-qm","historic")
        old=self.git("rev-parse","HEAD").decode().strip()
        second=png((4,5,6))
        image.write_bytes(second)
        self.add("other","# Other\n![Step](assets/step.png)")
        plan=maintenance.compare(self.m,"order",old)
        plan.update(approved=True,reason="restore")
        with self.assertRaises(ValueError):
            maintenance.restore(self.m,plan)
        plan.update(restore_assets=True,image_privacy_reviewed=True)
        maintenance.restore(self.m,plan)
        rel=plan["assets"]["assets/step.png"]["target"]
        self.assertEqual(first,(self.m.root/rel).read_bytes())
        self.assertEqual(second,image.read_bytes())
        self.assertIn(rel,(self.m.root/"chapters/order.md").read_text(encoding="utf-8"))
        self.assertIn("assets/step.png",(self.m.root/"chapters/other.md").read_text(encoding="utf-8"))
    def configure(self):
        css=self.root/"customer.css"
        css.write_text("body { color: #123456; }",encoding="utf-8")
        logo=self.root/"logo.png"
        logo.write_bytes(png((1,2,3)))
        self.m.cfg.update(template_profile="customer",template_profiles={"customer":{
            "reviewed":True,"title":"Customer Manual","lang":"en",
            "html_css":{"path":"customer.css","sha256":manual.sha(css.read_bytes())},
            "logo":{"path":"logo.png","sha256":manual.sha(logo.read_bytes())}}})
        return css
    def test_reviewed_profile_rejects_drift(self):
        css=self.configure()
        stage=self.root/"stage"
        stage.mkdir()
        args,cover=delivery_templates.profile(self.m,"html",stage)
        self.assertIn("--css",args)
        self.assertIn("![Logo](assets/reviewed/",cover)
        css.write_text("body {color:red;}",encoding="utf-8")
        with self.assertRaises(ValueError):
            delivery_templates.profile(self.m,"html",stage)
    @unittest.skipUnless(shutil.which("pandoc"),"Pandoc unavailable")
    def test_actual_profile_html(self):
        self.configure()
        self.add("order","# Order\nClick.")
        entry=self.m.select()["order"]
        proof=self.m.meta/"trace.txt"
        proof.write_text("synthetic gate fixture",encoding="utf-8")
        ev=dict(id="order",status="PASS",reviewed=True,source_sha256=entry["sha256"],
                snapshot=self.m.snapshot(),code_ref=entry["code_ref"],asset_hashes={},
                runtime_evidence=[dict(path=proof.relative_to(self.root).as_posix(),sha256=manual.sha(proof.read_bytes()))])
        manual.atomic(self.m.meta/"evidence/order.json",manual.jbytes(ev))
        result=self.m.export(self.m.select(),"html")
        self.assertEqual("EXPORTED_PENDING_RENDER_REVIEW",result["status"])
        html=(Path(result["path"])/"manual.html").read_text(encoding="utf-8")
        self.assertIn("Customer Manual",html)
        self.assertIn("#123456",html)
        self.assertIn("data:image/png",html)

    def test_asset_audit_and_privacy_scan(self):
        from quality import asset_audit
        self.add("one","# Order\nInternal example ID DEMO-123.")
        self.add("two","# Order\nInternal example ID DEMO-123.")
        self.m.cfg["sensitive_patterns"]={"customer-id":r"DEMO-\d+"}
        issues,_=self.m.inspect(self.m.select())
        self.assertTrue(any(x["issue"]=="configured sensitive pattern: customer-id" for x in issues))
        self.assertNotIn("DEMO-123",str(issues))
        self.assertEqual([["one","two"]],asset_audit(self.m)["duplicate_candidates"])

    def test_rendered_html_rejects_broken_or_duplicate_anchors(self):
        from quality import verify_rendered_html
        p=self.root/"page.html"
        p.write_text('<a href="#missing">Link</a>',encoding="utf-8")
        with self.assertRaises(ValueError):
            verify_rendered_html(p)
        p.write_text('<h1 id="x">A</h1><h2 id="x">B</h2>',encoding="utf-8")
        with self.assertRaises(ValueError):
            verify_rendered_html(p)
        p.write_text('<h1 id="x">A</h1><a href="#x">Link</a>',encoding="utf-8")
        verify_rendered_html(p)

    def test_external_link_requires_bound_review(self):
        self.add("order","# Order\n[Help](https://example.com/help)")
        entry=self.m.select()["order"]
        proof=self.m.meta/"trace.txt"
        proof.write_text("synthetic gate fixture",encoding="utf-8")
        ev=dict(id="order",status="PASS",reviewed=True,source_sha256=entry["sha256"],
                snapshot=self.m.snapshot(),code_ref=entry["code_ref"],asset_hashes={},
                runtime_evidence=[dict(path=proof.relative_to(self.root).as_posix(),sha256=manual.sha(proof.read_bytes()))])
        file=self.m.meta/"evidence/order.json"
        manual.atomic(file,manual.jbytes(ev))
        self.assertEqual("BLOCKED",self.m.verify(self.m.select())[0]["status"])
        ev["external_link_review"]={"https://example.com/help":{"status":"PASS",
            "evidence_path":proof.relative_to(self.root).as_posix(),"sha256":manual.sha(proof.read_bytes())}}
        manual.atomic(file,manual.jbytes(ev))
        self.assertEqual("EVIDENCE_PRESENT",self.m.verify(self.m.select())[0]["status"])
        proof.write_text("changed",encoding="utf-8")
        self.assertEqual("BLOCKED",self.m.verify(self.m.select())[0]["status"])

    def test_export_batch_resume_and_output_drift(self):
        from export_batch import run
        self.add("order","# Order\nClick.")
        entry=self.m.select()["order"]
        proof=self.m.meta/"trace.txt"
        proof.write_text("synthetic gate fixture",encoding="utf-8")
        ev=dict(id="order",status="PASS",reviewed=True,source_sha256=entry["sha256"],
                snapshot=self.m.snapshot(),code_ref=entry["code_ref"],asset_hashes={},
                runtime_evidence=[dict(path=proof.relative_to(self.root).as_posix(),sha256=manual.sha(proof.read_bytes()))])
        manual.atomic(self.m.meta/"evidence/order.json",manual.jbytes(ev))
        export=self.m.export
        def fail_html(selected,fmt,package=False,test_scope=None):
            if fmt=="html":
                raise OSError("synthetic failure")
            return export(selected,fmt,package,test_scope)
        with patch.object(self.m,"export",side_effect=fail_html):
            partial=run(self.m,self.m.select(),["md","html"],False,None,"export-1")
        self.assertEqual("PARTIAL",partial["status"])
        self.assertEqual("DONE",partial["formats"]["md"]["status"])
        def retry(selected,fmt,package=False,test_scope=None):
            # Isolate checkpoint mechanics from the Pandoc dependency.
            self.assertEqual("html",fmt)
            from delivery_review import record
            import tempfile
            output=Path(tempfile.mkdtemp(prefix="mock-html-",dir=self.m.dist))
            (output/"manual.html").write_text("<h1>Fixture</h1>",encoding="utf-8")
            manifest=record(self.m,output,fmt,selected,{"status":"FIXTURE_ONLY"},test_scope)
            return {"status":"EXPORTED_PENDING_RENDER_REVIEW","path":str(output),"manifest":manifest}
        with patch.object(self.m,"export",side_effect=retry):
            done=run(self.m,self.m.select(),["md","html"],False,None,"export-1")
        self.assertEqual("EXPORTED_PENDING_RENDER_REVIEW",done["status"])
        self.assertEqual(1,done["formats"]["md"]["attempts"])
        self.assertEqual(2,done["formats"]["html"]["attempts"])
        manifest=self.root/done["formats"]["md"]["manifest"]
        raw=manifest.read_bytes()
        manifest.write_bytes(raw+b" ")
        with self.assertRaises(ValueError):
            run(self.m,self.m.select(),["md","html"],False,None,"export-1")
        manifest.write_bytes(raw)
        output=self.root/done["formats"]["md"]["path"]/"manual.md"
        output.write_text("changed",encoding="utf-8")
        with self.assertRaises(ValueError):
            run(self.m,self.m.select(),["md","html"],False,None,"export-1")

    def test_execution_log_redacts_error_message(self):
        from runlog import RunLog
        log=RunLog(self.m,"fixture")
        log.event("capture","FAIL",error_type="ValueError",credential="DO-NOT-RECORD")
        rel=log.finish("BLOCKED",error=ValueError("PRIVATE-CONTENT"))
        text=(self.root/rel).read_text(encoding="utf-8")
        self.assertIn("ValueError",text)
        self.assertNotIn("PRIVATE-CONTENT",text)
        self.assertNotIn("DO-NOT-RECORD",text)

if __name__=="__main__":
    unittest.main()
