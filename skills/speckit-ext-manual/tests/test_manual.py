import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

P = Path(__file__).resolve().parents[1] / "scripts" / "manual.py"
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
        image.write_bytes(b"fixture1")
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
        image.write_bytes(b"fixture2")
        self.assertEqual("BLOCKED",self.x.verify(self.x.select())[0]["status"])

    def test_broken_and_unsafe_links_block(self):
        self.add(md="# Order\n![Missing](assets/missing.png)\n![Remote](https://example.com/a.png)")
        issues,_=self.x.inspect(self.x.select())
        self.assertGreaterEqual(len(issues),2)
        with self.assertRaises(ValueError):
            m.safe(self.root,"../escape")

if __name__ == "__main__":
    unittest.main()
