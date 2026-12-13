"""Disposable project tests for manual lifecycle helpers."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import manual
import maintenance

class MaintenanceTests(unittest.TestCase):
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
        with patch.object(manual,"inventory",return_value={}):
            self.m.init()
    def git(self,*args):
        return subprocess.check_output(["git","-C",str(self.root),*args])
    def entry(self,title="Order"):
        return dict(module="order",title=title,role="customer",lang="en",specs=["001"],
                    routes=["/orders"],version="1",release="1",code_ref="fixture")
    def add(self,ident="order",text="# Order\nClick."):
        return self.m.apply({"changes":[{"id":ident,"action":"add","entry":self.entry(),"markdown":text}]})
    def update(self,text,**extra):
        p=self.m.root/"chapters/order.md"
        change=dict(id="order",action="update",entry=self.entry(),markdown=text,
                    expected_sha256=manual.sha(p.read_bytes()),**extra)
        return self.m.apply({"changes":[change]})
    def test_protected_content(self):
        human="<!-- manual:human note -->\nCustomer-specific wording.\n<!-- /manual:human note -->\n"
        self.add(text="# Order\n"+human)
        with self.assertRaises(ValueError):
            self.update("# Order\nChanged.",human_edit_reviewed=True)
        self.update("# Order\nNew instruction.\n"+human)
        self.assertIn(human,(self.m.root/"chapters/order.md").read_text(encoding="utf-8"))
        with self.assertRaises(ValueError):
            manual.human_blocks("<!-- manual:human note -->\nIncomplete")
    def test_rename_and_move_keep_stable_id(self):
        self.add()
        self.add("linked","# Other\n[Order](chapters/order.md)")
        entry=self.m.select()["order"]
        result=maintenance.migrate(self.m,{"approved":True,"reason":"move module","id":"order",
            "expected_sha256":entry["sha256"],"metadata":{"module":"sales","title":"Sales order"}})
        self.assertEqual("APPLIED",result["status"])
        self.assertEqual("sales",self.m.select()["order"]["module"])
        self.assertEqual("chapters/order.md",self.m.select()["order"]["source"])
        self.assertEqual([],self.m.inspect(self.m.select())[0])
    def test_history_compare_and_restore(self):
        self.add()
        self.git("add","docs/manuals")
        self.git("commit","-qm","first manual")
        old=self.git("rev-parse","HEAD").decode().strip()
        self.update("# Order\nNew instruction.")
        preview=maintenance.compare(self.m,"order",old)
        self.assertIn("-New instruction.",preview["diff"])
        plan={**preview,"approved":True,"reason":"reviewed restore"}
        result=maintenance.restore(self.m,plan)
        self.assertEqual(old,result["restored_commit"])
        self.assertEqual("# Order\nClick.",(self.m.root/"chapters/order.md").read_text(encoding="utf-8"))
        with self.assertRaises(ValueError):
            maintenance.restore(self.m,plan)
    def test_resumable_batch_retains_completed_work(self):
        plan={"reviewed":True,"run_id":"batch-1","changes":[
            {"action":"add","id":i,"entry":self.entry(i),"markdown":"# "+i}
            for i in ("first","second")]}
        apply=self.m.apply
        def fail_second(p):
            if p["changes"][0]["id"]=="second":
                raise OSError("synthetic failure")
            return apply(p)
        with patch.object(self.m,"apply",side_effect=fail_second):
            partial=maintenance.run_batch(self.m,plan)
        self.assertEqual("PARTIAL",partial["status"])
        self.assertEqual("DONE",partial["items"]["first"]["status"])
        self.assertEqual("FAILED",partial["items"]["second"]["status"])
        history=len(self.m.registry()["history"])
        done=maintenance.run_batch(self.m,plan)
        self.assertEqual("COMPLETED",done["status"])
        self.assertEqual(2,done["items"]["second"]["attempts"])
        self.assertEqual(1,done["items"]["first"]["attempts"])
        self.assertEqual(history+1,len(self.m.registry()["history"]))
        self.assertEqual("COMPLETED",maintenance.run_batch(self.m,plan)["status"])
        self.assertEqual(history+1,len(self.m.registry()["history"]))
    def test_batch_refuses_changed_completed_chapter(self):
        plan={"reviewed":True,"run_id":"batch-2","changes":[
            {"action":"add","id":"first","entry":self.entry(),"markdown":"# First"}]}
        maintenance.run_batch(self.m,plan)
        (self.m.root/"chapters/first.md").write_text("# Edited",encoding="utf-8")
        with self.assertRaises(ValueError):
            maintenance.run_batch(self.m,plan)

    def test_scope_rejects_writes_and_explicit_delivery(self):
        self.add()
        self.m.cfg["excluded_specs"]=["001"]
        self.assertEqual({},self.m.select(apply_scope=True))
        with self.assertRaises(ValueError):
            self.m.select(ids=["order"],apply_scope=True)
        with self.assertRaises(ValueError):
            self.update("# Order\nBlocked.")
        with self.assertRaises(ValueError):
            self.add("new")
        self.assertEqual(["order"],list(self.m.select(spec="001")))
        self.assertEqual([],list(self.m.select(spec="002")))

    def test_migration_rejects_changed_anchor(self):
        self.add(text="# Order {#order-title}\n## Steps {#steps}\nClick.")
        entry=self.m.select()["order"]
        plan={"approved":True,"reason":"rename","id":"order",
              "expected_sha256":entry["sha256"],"metadata":{"title":"Sales order"},
              "markdown":"# Sales order\n## New steps\nClick."}
        with self.assertRaises(ValueError):
            maintenance.migrate(self.m,plan)
        plan["markdown"]="# Sales order {#order-title}\n## New steps {#steps}\nClick."
        self.assertEqual("APPLIED",maintenance.migrate(self.m,plan)["status"])

if __name__=="__main__":
    unittest.main()
