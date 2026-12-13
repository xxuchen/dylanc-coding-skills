import importlib.util
import json
import os
from pathlib import Path
import subprocess
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

P = Path(__file__).resolve().parents[1] / "scripts" / "manual.py"
sys.path.insert(0,str(P.parent))
from test_delivery_assets import png
S = importlib.util.spec_from_file_location("manual", P)
m = importlib.util.module_from_spec(S)
S.loader.exec_module(m)

class ManualTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.home = self.root / "fake-home"
        self.home.mkdir()
        patcher = patch.object(Path, "home", return_value=self.home)
        patcher.start()
        self.addCleanup(patcher.stop)
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        (self.root / "app.txt").write_text("v1")
        subprocess.run(["git", "-C", str(self.root), "add", "app.txt"], check=True)
        self.x = m.Manual(self.root)
        # Synthetic gate-plumbing fixtures are not semantic acceptance.
        self.x.cfg["require_operation_review"]=False
        # Unit tests must not repeatedly launch a browser or depend on local tools.
        probe = patch.object(m, "inventory", return_value={})
        probe.start()
        self.addCleanup(probe.stop)
        self.x.init()

    def entry(self, title="Order"):
        return dict(module="order", title=title, role="customer", lang="en",
                    specs=["001"], routes=["/orders"], version="1", release="1.0",
                    code_ref="test-fixture")

    def add(self, ident="order", md="# Order\n\nClick Create."):
        return self.x.apply({"changes":[{"action":"add","id":ident,"entry":self.entry(),"markdown":md}]})

    def test_init_idempotent(self):
        cfg = self.x.cfg_path.read_bytes()
        reg = self.x.reg.read_bytes()
        self.x.init()
        self.assertEqual(cfg, self.x.cfg_path.read_bytes())
        self.assertEqual(reg, self.x.reg.read_bytes())

    def test_add_select_and_duplicate_rejected(self):
        self.add()
        self.assertEqual(["order"], list(self.x.select(module="order", role="customer")))
        with self.assertRaises(ValueError):
            self.add()
        self.assertEqual([], list(self.x.select(lang="zh-CN")))

    def test_update_preserves_other_chapter(self):
        self.add()
        self.add("other")
        other = self.x.root / "chapters/other.md"
        before = other.read_bytes()
        reg = self.x.registry()["chapters"]["order"]
        self.x.apply({"changes":[dict(action="update", id="order",
            expected_sha256=reg["sha256"], entry=self.entry("New"), markdown="# New\n\nUpdated.") ]})
        self.assertEqual(before, other.read_bytes())
        self.assertEqual("New", self.x.registry()["chapters"]["order"]["title"])

    def test_human_edit_requires_review(self):
        self.add()
        p = self.x.root / "chapters/order.md"
        p.write_text("# Order\nHuman addition", encoding="utf-8")
        old = p.read_bytes()
        change = dict(action="update", id="order", expected_sha256=m.sha(old),
                      entry=self.entry(), markdown="# Revised")
        with self.assertRaises(ValueError):
            self.x.apply({"changes":[change]})
        self.assertEqual(old, p.read_bytes())

    def test_bad_plan_no_partial_write(self):
        with self.assertRaises(ValueError):
            self.x.apply({"changes":[dict(action="add",id="valid",entry=self.entry(),markdown="# Valid"),
                                     dict(action="add",id="../bad",entry=self.entry(),markdown="# Bad")]})
        self.assertFalse((self.x.root/"chapters/valid.md").exists())

    def test_removal_requires_approval(self):
        self.add()
        entry=self.x.registry()["chapters"]["order"]
        change=dict(action="remove",id="order",expected_sha256=entry["sha256"])
        with self.assertRaises(ValueError):
            self.x.apply({"changes":[change]})
        change.update(approved_removal=True,reason="fixture removal")
        self.x.apply({"changes":[change]})
        self.assertNotIn("order",self.x.registry()["chapters"])

    def test_missing_or_stale_evidence_blocks_export(self):
        self.add()
        selected=self.x.select()
        self.assertEqual("BLOCKED",self.x.export(selected,"md")["status"])
        evidence = self.x.meta / "evidence/order.json"
        artifact = self.x.meta / "trace.txt"
        artifact.write_text("synthetic test artifact")
        entry=selected["order"]
        ev=dict(id="order",status="PASS",reviewed=True,source_sha256=entry["sha256"],
                snapshot=self.x.snapshot(),code_ref=entry["code_ref"],asset_hashes={},
                runtime_evidence=[dict(path=artifact.relative_to(self.root).as_posix(),sha256=m.sha(artifact.read_bytes()))])
        evidence.write_text(json.dumps(ev))
        # A fixture tests gate plumbing only, never actual browser verification.
        result=self.x.export(selected,"md",package=True)
        self.assertEqual("EXPORTED_PENDING_RENDER_REVIEW",result["status"])
        self.assertTrue((Path(result["path"])/"manual.md").is_file())
        self.assertTrue(Path(result["archive"]).is_file())
        (self.root/"app.txt").write_text("v2")
        self.assertEqual("BLOCKED",self.x.export(selected,"md")["status"])

    def test_asset_changed_after_review_blocks(self):
        image=self.x.root/"assets/example.png"
        image.write_bytes(png((1,2,3)))
        self.add(md="# Order\n![Image](assets/example.png)")
        entry=self.x.select()["order"]
        artifact=self.x.meta/"trace.txt"
        artifact.write_bytes(b"fixture")
        ev=dict(id="order",status="PASS",reviewed=True,source_sha256=entry["sha256"],
                snapshot=self.x.snapshot(),code_ref=entry["code_ref"],
                asset_hashes={"assets/example.png":m.sha(image.read_bytes())},
                runtime_evidence=[dict(path=artifact.relative_to(self.root).as_posix(),sha256=m.sha(artifact.read_bytes()))])
        (self.x.meta/"evidence/order.json").write_text(json.dumps(ev))
        self.assertEqual("EVIDENCE_PRESENT",self.x.verify(self.x.select())[0]["status"])
        image.write_bytes(png((4,5,6)))
        self.assertEqual("BLOCKED",self.x.verify(self.x.select())[0]["status"])

    def test_broken_and_unsafe_links_block(self):
        self.add(md="# Order\n![Missing](assets/missing.png)\n![Remote](https://example.com/a.png)")
        issues,_=self.x.inspect(self.x.select())
        self.assertGreaterEqual(len(issues),2)
        with self.assertRaises(ValueError):
            m.safe(self.root,"../escape")

    def test_repeat_update_is_noop(self):
        self.add()
        before = self.x.reg.read_bytes()
        prior = self.x.select()["order"]
        result = self.x.apply({"changes":[dict(action="update", id="order",
            expected_sha256=prior["sha256"], entry=self.entry(),
            markdown="# Order\n\nClick Create.")]})
        self.assertEqual("NO_CHANGES", result["status"])
        self.assertEqual(before, self.x.reg.read_bytes())

    def test_quality_report_is_internal(self):
        self.add()
        path = self.x.meta / "evidence/order.json"
        path.write_text(json.dumps({"status":"PARTIAL"}), encoding="utf-8")
        result = self.x.report(self.x.select())
        self.assertEqual("BLOCKED", result["status"])
        self.assertEqual("PARTIAL", result["chapter_results"][0]["status"])
        folder = Path(result["report_path"])
        self.assertTrue(folder.is_relative_to(self.x.meta))
        self.assertTrue((folder/"report.md").is_file())
        self.assertTrue((folder/"report.json").is_file())
        path.write_text("{broken json", encoding="utf-8")
        self.assertEqual("BLOCKED", self.x.report(self.x.select())["status"])

    def test_export_uses_configured_formats(self):
        self.add()
        cfg = dict(self.x.cfg, formats=["md", "html"])
        m.atomic(self.x.cfg_path, m.jbytes(cfg))
        with patch.object(m.Manual, "export", return_value={"status":"EXPORTED_PENDING_RENDER_REVIEW"}) as export:
            self.assertEqual(0, m.main(["--project", str(self.root), "export"]))
            self.assertEqual(["md","html"], [c.args[1] for c in export.call_args_list])

    def test_orphan_asset_quarantine(self):
        self.add(md="# Order\n![Used](assets/used.png)")
        used = self.x.root / "assets/used.png"
        unused = self.x.root / "assets/unused.png"
        used.write_bytes(png((7,8,9)))
        unused.write_bytes(png((10,11,12)))
        candidates = self.x.orphan_assets()
        self.assertEqual({"assets/unused.png": m.sha(png((10,11,12)))}, candidates)
        with self.assertRaises(ValueError):
            self.x.prune_assets({"approved": True, "assets": {"assets/used.png": m.sha(png((7,8,9)))}})
        self.assertTrue(used.is_file())
        result = self.x.prune_assets({"approved": True, "assets": candidates})
        self.assertEqual("QUARANTINED", result["status"])
        self.assertFalse(unused.exists())
        self.assertEqual(png((10,11,12)), (Path(result["path"])/"assets/unused.png").read_bytes())

    def test_combined_source_scopes_anchors_and_toc(self):
        self.add(md="# Order\n[Other](chapters/other.md#steps)\n## Steps\n[Local](#steps)")
        self.add("other", "# Other\n## Steps\n[Back](chapters/order.md)")
        selected = self.x.select()
        sources = {k:(self.x.root/v["source"]).read_text(encoding="utf-8") for k,v in selected.items()}
        combined = m.combined_source(selected, sources)
        self.assertIn("1. [Order](#chapter-order)", combined)
        self.assertIn("[Other](#chapter-other-h2)", combined)
        self.assertIn("[Local](#chapter-order-h2)", combined)
        self.assertIn("[Back](#chapter-order)", combined)
        self.assertIn('<a id="chapter-other-h2"></a>', combined)
        converted = m.combined_source(selected, sources, False)
        self.assertIn("## Steps {#chapter-other-h2}", converted)
        self.assertEqual([], self.x.inspect(selected)[0])

    def test_missing_anchor_and_internal_address(self):
        self.add(md="# Order\n[Bad](#absent)\n[Dev](http://192.168.1.5/app)")
        issues, _ = self.x.inspect(self.x.select())
        self.assertIn("missing or invalid local anchor", [i["issue"] for i in issues])
        self.assertIn("internal or disallowed URL", [i["issue"] for i in issues])

    def test_required_sections_and_scope(self):
        self.add()
        self.x.cfg["required_sections"] = ["Steps"]
        self.assertIn("missing required section: Steps", [i["issue"] for i in self.x.inspect(self.x.select())[0]])
        self.x.cfg["exclude_modules"] = ["order"]
        self.assertEqual({}, self.x.select(apply_scope=True))
        self.assertEqual(1, len(self.x.select()))

    def test_required_review_checks(self):
        self.add()
        entry = self.x.select()["order"]
        artifact = self.x.meta/"trace.txt"
        artifact.write_text("fixture", encoding="utf-8")
        ev = dict(id="order",status="PASS",reviewed=True,source_sha256=entry["sha256"],
                  snapshot=self.x.snapshot(),code_ref=entry["code_ref"],asset_hashes={},
                  runtime_evidence=[dict(path=artifact.relative_to(self.root).as_posix(),sha256=m.sha(artifact.read_bytes()))])
        path = self.x.meta/"evidence/order.json"
        self.x.cfg["required_review_checks"] = ["privacy"]
        path.write_text(json.dumps(ev),encoding="utf-8")
        self.assertEqual("BLOCKED",self.x.verify(self.x.select())[0]["status"])
        ev["review_checks"] = {"privacy":"PASS"}
        path.write_text(json.dumps(ev),encoding="utf-8")
        self.assertEqual("EVIDENCE_PRESENT",self.x.verify(self.x.select())[0]["status"])

    def test_reviewed_import(self):
        # Load import helper against the same Manual module.
        spec = importlib.util.spec_from_file_location("manual_import_fixture", P.with_name("import_manual.py"))
        imp = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {"manual":m}):
            spec.loader.exec_module(imp)
        source = self.root/"existing.md"
        source.write_text("# Existing\nDo this.\n\n# Second\nDo that.\n",encoding="utf-8")
        prepared = imp.prepare(self.x, source)
        draft = Path(prepared["draft"])
        plan = dict(reviewed=True,draft=draft.relative_to(self.x.meta).as_posix(),
                    draft_sha256=m.sha(draft.read_bytes()),chapters=[
                        dict(id="existing",entry=self.entry("Existing"),first_line=1,last_line=3),
                        dict(id="second",entry=self.entry("Second"),first_line=4,last_line=5)])
        self.assertEqual("APPLIED",imp.commit_import(self.x,plan)["status"])
        self.assertEqual({"existing","second"},set(self.x.select()))
        self.assertEqual("# Existing\nDo this.\n",(self.x.root/"chapters/existing.md").read_text(encoding="utf-8"))
        with self.assertRaises(ValueError):
            imp.commit_import(self.x,plan)
        self.assertEqual("# Existing\nDo this.\n\n# Second\nDo that.\n",source.read_text(encoding="utf-8"))

    @unittest.skipUnless(shutil.which("pandoc"), "Pandoc unavailable")
    def test_real_site_and_docx_export(self):
        self.add(md="# Order\n[Steps](#steps)\n## Steps\nClick Save.")
        entry = self.x.select()["order"]
        artifact = self.x.meta/"trace.txt"
        artifact.write_text("synthetic gate fixture",encoding="utf-8")
        ev=dict(id="order",status="PASS",reviewed=True,source_sha256=entry["sha256"],
                snapshot=self.x.snapshot(),code_ref=entry["code_ref"],asset_hashes={},
                runtime_evidence=[dict(path=artifact.relative_to(self.root).as_posix(),sha256=m.sha(artifact.read_bytes()))])
        m.atomic(self.x.meta/"evidence/order.json",m.jbytes(ev))
        site=self.x.export(self.x.select(),"site")
        self.assertEqual("EXPORTED_PENDING_RENDER_REVIEW",site["status"])
        html=(Path(site["path"])/"index.html").read_text(encoding="utf-8")
        self.assertIn('id="chapter-order-h2"',html)
        self.assertIn('href="#chapter-order-h2"',html)
        self.assertIn("Revision history"," ".join(html.split()))
        doc=self.x.export(self.x.select(),"docx")
        self.assertTrue((Path(doc["path"])/"manual.docx").read_bytes().startswith(b"PK"))

    def test_deleted_source_returns_blocked_not_exception(self):
        self.add()
        path=self.x.root/"chapters/order.md"
        path.unlink()
        self.assertEqual("BLOCKED",self.x.verify(self.x.select())[0]["status"])
        self.assertEqual("BLOCKED",self.x.report(self.x.select())["semantic_status"])
        self.assertEqual("BLOCKED",self.x.export(self.x.select(),"md")["status"])

    def test_export_aborts_when_reviewed_source_changes_during_conversion(self):
        self.add()
        entry=self.x.select()["order"]
        proof=self.x.meta/"proof.txt"
        proof.write_text("synthetic fixture",encoding="utf-8")
        ev=dict(id="order",status="PASS",reviewed=True,source_sha256=entry["sha256"],
                snapshot=self.x.snapshot(),code_ref=entry["code_ref"],asset_hashes={},
                runtime_evidence=[dict(path=proof.relative_to(self.root).as_posix(),sha256=m.sha(proof.read_bytes()))])
        m.atomic(self.x.meta/"evidence/order.json",m.jbytes(ev))
        actual=self.x.revisions
        def drift(selected):
            result=actual(selected)
            (self.x.root/"chapters/order.md").write_text("# Changed",encoding="utf-8")
            return result
        with patch.object(self.x,"revisions",side_effect=drift):
            with self.assertRaises(ValueError):
                self.x.export(self.x.select(),"md")
        self.assertEqual([],list(self.x.dist.iterdir()))

    def test_delivery_root_cannot_overlap_internal_or_registry(self):
        for dist in (".specify","docs/manuals/registry.json"):
            cfg=dict(self.x.cfg,dist=dist)
            m.atomic(self.x.cfg_path,m.jbytes(cfg))
            with self.assertRaises(ValueError):
                m.Manual(self.root)

    def test_alternate_markdown_links_block_all_formats(self):
        self.add(md="# Order\n![Step][hidden]\n\n[hidden]: https://example.com/secret.png\n")
        self.assertEqual("BLOCKED",self.x.export(self.x.select(),"md")["status"])
        self.assertTrue(any("reference-style" in x["issue"] for x in self.x.inspect(self.x.select())[0]))

    def test_unregistered_chapter_blocks_asset_pruning(self):
        self.add()
        asset=self.x.root/"assets/unknown.png"
        asset.write_bytes(png((1,2,3)))
        (self.x.root/"chapters/unregistered.md").write_text("# Unknown\n![Image](assets/unknown.png)",encoding="utf-8")
        with self.assertRaises(ValueError):
            self.x.prune_assets({"approved":True,"assets":{"assets/unknown.png":m.sha(asset.read_bytes())}})
        self.assertTrue(asset.is_file())

if __name__ == "__main__":
    unittest.main()
