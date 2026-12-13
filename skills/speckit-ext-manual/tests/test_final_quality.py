"""Final-quality regression fixtures, not customer or independent-agent acceptance."""
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import manual
import maintenance
import workflow_run
from render_checks import check_docx,check_pdf,check_coverage,decode_raster
from test_delivery_assets import png

class QualityTests(unittest.TestCase):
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
                     ["config","user.name","Fixture"],["commit","--allow-empty","-qm","initial"]):
            self.git(*args)
        self.m=manual.Manual(self.root)
        self.m.cfg["require_operation_review"]=False
        with patch.object(manual,"inventory",return_value={}):
            self.m.init()
    def git(self,*args):
        return subprocess.check_output(["git","-C",str(self.root),*args])
    def add(self,ident,text):
        entry=dict(module="order",title="Order",role="customer",lang="en",specs=["001"],
                    routes=["/orders"],version="1",release="1",code_ref="fixture")
        self.m.apply({"changes":[dict(id=ident,action="add",entry=entry,markdown=text)]})
    def proof(self,ident,assets=None):
        entry=self.m.select()[ident]
        proof=self.m.meta/"fixture-proof.txt"
        proof.write_text("Synthetic gate fixture only",encoding="utf-8")
        ev=dict(id=ident,status="PASS",reviewed=True,source_sha256=entry["sha256"],
                snapshot=self.m.snapshot(),code_ref=entry["code_ref"],asset_hashes=assets or {},
                runtime_evidence=[{"path":proof.relative_to(self.root).as_posix(),"sha256":manual.sha(proof.read_bytes())}])
        manual.atomic(self.m.meta/("evidence/"+ident+".json"),manual.jbytes(ev))
    def test_restore_nonimage_asset_without_overwrite(self):
        asset=self.m.root/"assets/help.txt"
        asset.write_text("old instructions",encoding="utf-8")
        self.add("order","# Order\n[Instructions](assets/help.txt)")
        self.git("add","docs/manuals")
        self.git("commit","-qm","historic")
        ref=self.git("rev-parse","HEAD").decode().strip()
        asset.write_text("new instructions",encoding="utf-8")
        self.add("other","# Other\n[Instructions](assets/help.txt)")
        plan=maintenance.compare(self.m,"order",ref)
        plan.update(approved=True,reason="recover",restore_assets=True)
        with self.assertRaises(ValueError):
            maintenance.restore(self.m,plan)
        plan["attachment_privacy_reviewed"]=True
        maintenance.restore(self.m,plan)
        new=plan["assets"]["assets/help.txt"]["target"]
        self.assertEqual("old instructions",(self.m.root/new).read_text(encoding="utf-8"))
        self.assertEqual("new instructions",asset.read_text(encoding="utf-8"))
    def test_workflow_requires_review_and_preserves_completed_stage(self):
        from runlog import RunLog
        workflow_run.start(self.m,"wf",{"reviewed":True,"target":"order"})
        with self.assertRaises(ValueError):
            workflow_run.advance(self.m,"wf","capture","begin",{})
        workflow_run.advance(self.m,"wf","impact","begin",{})
        proof=self.m.meta/"impact-fixture.json"
        proof.write_text("{}",encoding="utf-8")
        with patch.dict(os.environ,{"SPECKIT_MANUAL_RUN_ID":"wf"}):
            log=RunLog(self.m,"fixture")
            self.assertEqual("impact",log.record["stage"])
            self.assertEqual("wf",log.record["workflow_run_id"])
            log.finish("COMPLETED")
        workflow_run.advance(self.m,"wf","impact","done",{"reviewed":True,"artifacts":[proof.relative_to(self.root).as_posix()]})
        workflow_run.advance(self.m,"wf","prepare","begin",{})
        workflow_run.advance(self.m,"wf","prepare","fail",{"error_type":"FixtureFailure"})
        with self.assertRaises(ValueError):
            workflow_run.advance(self.m,"wf","prepare","begin",{"retry_reviewed":True})
        record=workflow_run.advance(self.m,"wf","prepare","begin",{"retry_reviewed":True,"side_effects_reconciled":True})
        self.assertEqual(2,record["stages"]["prepare"]["attempts"])
        self.assertEqual("DONE",record["stages"]["impact"]["status"])
        proof.write_text("changed",encoding="utf-8")
        with self.assertRaises(ValueError):
            workflow_run.status(self.m,"wf")
    @unittest.skipUnless(shutil.which("pandoc"),"Pandoc unavailable")
    def test_real_word_links(self):
        self.add("order","# Order\n[Steps](#steps)\n## Steps\nClick.")
        self.proof("order")
        result=self.m.export(self.m.select(),"docx")
        path=Path(result["path"])/"manual.docx"
        self.assertGreaterEqual(check_docx(path)["internal_links"],1)
        self.assertEqual("STRUCTURE_PRESENT",result["render_check"]["status"])
    @unittest.skipUnless(shutil.which("pandoc"),"Pandoc unavailable")
    def test_real_word_page_style(self):
        try:
            from docx import Document
            from PIL import Image
        except ImportError:
            self.skipTest("python-docx/Pillow unavailable")
        image=self.m.root/"assets/step.png"
        Image.new("RGB",(1920,1080),"white").save(image)
        self.add("order","# Order\n![Step](assets/step.png)\n## Steps\nClick.")
        self.m.cfg.update(template_profile="fixture",template_profiles={"fixture":{
            "reviewed":True,"title":"Fixture Manual","image_layout":{"max_width":5.5,"max_height":6},
            "page_style":{"header":"Fixture Header","footer":"Fixture Footer",
                          "page_numbers":True,"cover_page":True,"watermark":"Review & Draft"}}})
        self.proof("order",{"assets/step.png":manual.sha(image.read_bytes())})
        result=self.m.export(self.m.select(),"docx")
        doc=Document(Path(result["path"])/"manual.docx")
        self.assertIn("Fixture Header",doc.sections[0].header.paragraphs[0].text)
        self.assertIn("Fixture Footer",doc.sections[0].footer.paragraphs[0].text)
        self.assertIn("PAGE",doc.sections[0].footer._element.xml)
        V="{urn:schemas-microsoft-com:vml}"
        watermarks=[e.get("string") for e in doc.sections[0].header._element.iter(V+"textpath") if e.get("string")]
        self.assertEqual(["Review & Draft"],watermarks)
        self.assertTrue(any(p.paragraph_format.page_break_before for p in doc.paragraphs if p.style.name=="Heading 1"))
        self.assertTrue(doc.inline_shapes)
        self.assertLessEqual(doc.inline_shapes[0].width.inches,5.51)

    @unittest.skipUnless(shutil.which("pandoc") and shutil.which("xelatex"),"Pandoc/XeLaTeX unavailable")
    def test_real_pdf_links(self):
        try:
            import pypdf
        except ImportError:
            self.skipTest("pypdf unavailable")
        # ASCII fixture uses default fonts; customer CJK fonts require separate render review.
        self.add("order","# Order\n[Steps](#steps)\n## Steps\nClick.")
        self.m.cfg["pdf_engine"]="xelatex"
        self.m.cfg.update(template_profile="fixture",template_profiles={"fixture":{
            "reviewed":True,"title":"Fixture Manual","pdf_mainfont":"Noto Sans CJK SC",
            "page_style":{"header":"Fixture Header","footer":"Fixture Footer",
                          "page_numbers":True,"watermark":"DRAFT","cover_page":True}}})
        self.proof("order")
        result=self.m.export(self.m.select(),"pdf")
        check=check_pdf(Path(result["path"])/"manual.pdf")
        self.assertGreaterEqual(check["internal_links"],1)
        self.assertGreaterEqual(check["pages"],1)
        text=" ".join(p.extract_text() or "" for p in pypdf.PdfReader(str(Path(result["path"])/"manual.pdf")).pages)
        self.assertIn("Fixture Manual"," ".join(text.split()))
    def test_source_link_inventory_blocks_lost_targets(self):
        expected={"links":["#step","https://example.com/help","assets/help.txt"],
                  "images":["assets/step.png"]}
        with self.assertRaises(ValueError):
            check_coverage(expected,["#other","https://example.com/help","assets/help.txt"],1,"html")
        with self.assertRaises(ValueError):
            check_coverage(expected,["#step","https://example.com/help"],1,"docx")
        with self.assertRaises(ValueError):
            check_coverage(expected,["#step","https://example.com/help","assets/help.txt"],0,"docx")
        self.assertEqual("COUNTS_AND_EXTERNAL_TARGETS_CHECKED",
            check_coverage(expected,["#step","https://example.com/help","assets/help.txt"],1,"html")["coverage"])
    def test_decode_rejects_truncated_image(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow unavailable")
        import io
        buf=io.BytesIO()
        Image.new("RGB",(64,64),"white").save(buf,format="PNG")
        decode_raster(buf.getvalue())
        with self.assertRaises((OSError,ValueError,SyntaxError)):
            decode_raster(buf.getvalue()[:40])
    def test_image_layout_preserves_aspect_and_no_upscale(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow unavailable")
        from layout import fit_images
        stage=self.root/"layout"
        (stage/"assets").mkdir(parents=True)
        Image.new("RGB",(1920,1080),"white").save(stage/"assets/wide.png")
        Image.new("RGB",(100,100),"white").save(stage/"assets/small.png")
        text=fit_images("![Wide](assets/wide.png)\n![Small](assets/small.png)",stage)
        self.assertIn("{width=5.800in}",text)
        self.assertIn("{width=1.042in}",text)

if __name__=="__main__":
    unittest.main()
