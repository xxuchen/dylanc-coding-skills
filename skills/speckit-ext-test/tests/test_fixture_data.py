"""Real SQLite data ownership tests: no business or remote database access."""
import json
import sqlite3
from pathlib import Path
import subprocess
import sys
import unittest
import uuid
import test_runtime
import fixture_data as d
import reconcile as r
import runtime
import runtime_session as session
from design_fixture import prepare_design


class FixtureDataTests(unittest.TestCase):
    def setUp(self):
        self.rt=test_runtime.RuntimeTests("test_real_owned_process_job_gate_cleanup")
        self.rt.setUp()
        self.addCleanup(self.rt.doCleanups)
        self.root,self.run=self.rt.root,self.rt.run
        self.dbpath=self.root/"fixture.db"
        self.spec={"database":"fixture.db","table":"speckit_fixture_orders",
                   "owner":"speckit-"+uuid.uuid4().hex,"payload":"synthetic-order","target_sha256":r.sha(b"disposable-db")}
        with sqlite3.connect(self.dbpath) as db:
            db.execute("CREATE TABLE speckit_fixture_identity (target_sha256 TEXT NOT NULL)")
            db.execute("INSERT INTO speckit_fixture_identity VALUES (?)",(self.spec["target_sha256"],))
            db.execute("CREATE TABLE speckit_fixture_orders (owner TEXT PRIMARY KEY NOT NULL, payload TEXT NOT NULL)")
            db.execute("INSERT INTO speckit_fixture_orders VALUES ('existing-user','do not touch')")
        path=self.root/runtime.CONFIG
        config=r.read_json(path)
        config["allow_owned_sqlite_fixture"]=True
        path.write_text(json.dumps(config),encoding="utf-8")
        self.rt.spec["config_sha256"]=r.digest(path)
        for c in self.rt.spec["components"]:
            c["expected"]["config"]=r.digest(path)
        self.rt.spec["data_fixture"]=self.spec
        self.rt.prepare()
        self.bound=runtime.contract(self.root,self.run,self.rt.plan)
        self.contract=self.bound["contract_sha256"]

    def rows(self):
        with sqlite3.connect(self.dbpath) as db:
            return db.execute("SELECT owner,payload FROM speckit_fixture_orders ORDER BY owner").fetchall()

    def create(self):
        return d.create(self.root,self.run,self.spec,self.contract)

    def clean(self):
        return d.cleanup(self.root,self.run,self.spec,self.contract)

    def test_exact_cleanup_and_idempotence(self):
        self.create()
        self.assertIn((self.spec["owner"],self.spec["payload"]),self.rows())
        d.check_active(self.root,self.run,self.bound)
        self.clean()
        self.clean()
        self.assertEqual(self.rows(),[("existing-user","do not touch")])
        hashes={}
        d.check_completion(self.root,self.run,self.spec,self.contract,hashes)
        self.assertEqual(set(hashes),{d.CREATED,d.CLEANED})

    def test_owner_collision_preserves_existing_row(self):
        with sqlite3.connect(self.dbpath) as db:
            db.execute("INSERT INTO speckit_fixture_orders VALUES (?,?)",(self.spec["owner"],"existing"))
        with self.assertRaises(ValueError):
            self.create()
        self.assertFalse((self.run/d.PENDING).exists())
        self.assertIn((self.spec["owner"],"existing"),self.rows())

    def test_changed_owned_row_is_preserved_and_blocks(self):
        self.create()
        with sqlite3.connect(self.dbpath) as db:
            db.execute("UPDATE speckit_fixture_orders SET payload='changed' WHERE owner=?",(self.spec["owner"],))
        with self.assertRaises(ValueError):
            d.check_active(self.root,self.run,self.bound)
        with self.assertRaises(ValueError):
            self.clean()
        self.assertIn((self.spec["owner"],"changed"),self.rows())
        self.assertTrue((self.run/d.PENDING).exists())

    def test_unknown_ownership_never_cleaned(self):
        self.create()
        (self.run/d.CREATED).unlink()
        with self.assertRaises(ValueError):
            self.clean()
        self.assertIn((self.spec["owner"],self.spec["payload"]),self.rows())

    def test_wrong_database_marker_prevents_insert(self):
        with sqlite3.connect(self.dbpath) as db:
            db.execute("UPDATE speckit_fixture_identity SET target_sha256=?",(r.sha(b"wrong"),))
        with self.assertRaises(ValueError):
            self.create()
        self.assertEqual(self.rows(),[("existing-user","do not touch")])

    def test_trigger_schema_rejected(self):
        with sqlite3.connect(self.dbpath) as db:
            db.execute("CREATE TRIGGER unexpected AFTER INSERT ON speckit_fixture_orders BEGIN DELETE FROM quote; END")
        with self.assertRaises(ValueError):
            self.create()
        self.assertEqual(self.rows(),[("existing-user","do not touch")])

    def test_missing_explicit_enablement_rejected(self):
        config=r.read_json(self.root/runtime.CONFIG)
        config.pop("allow_owned_sqlite_fixture")
        with self.assertRaises(ValueError):
            d.validate(self.root,self.run,self.spec,config,self.bound["components"])

    def test_cross_run_pending_blocks(self):
        path=self.root/r.RUNS/"other-data"
        path.mkdir()
        (path/d.PENDING).write_text("{}",encoding="utf-8")
        with self.assertRaises(ValueError):
            runtime.contract(self.root,self.run,self.rt.plan)

    def test_real_session_reads_owned_row_then_removes_only_that_row(self):
        f=self.rt.f
        f.job["argv"]=[sys.executable,"-c",
            "import sqlite3; from pathlib import Path; "
            "db=sqlite3.connect('fixture.db'); row=db.execute('SELECT payload FROM speckit_fixture_orders WHERE owner=?',("
            +repr(self.spec["owner"])+",)).fetchone(); db.close(); assert row==("+repr(self.spec["payload"])+",); "
            "Path("+repr(str(f.report))+").write_text("+repr(f.xml)+",encoding='utf-8')"]
        self.rt.targets={"http":[],"sqlite":{"db":"fixture.db"}}
        self.rt.prepare()
        for name in ("test-matrix.json","test-case-review.md","test-plan.md","test-plan-review.md"):
            (self.run/name).unlink()
        prepare_design(self.root,self.run,self.rt.plan,"spec.md")
        result=session.session(self.root,self.run)
        self.assertEqual(result["status"],"EXECUTED_REVIEW_REQUIRED",result)
        self.assertEqual(result["jobs"],{"api":0})
        self.assertEqual(self.rows(),[("existing-user","do not touch")])
        gate=f.call("gate")
        self.assertEqual(gate.returncode,0,gate.stdout+gate.stderr)
        value=json.loads(gate.stdout)
        self.assertIn(d.CLEANED,value["input_hashes"])
        # A same-token row reappearing must block recalculation, not be deleted.
        with sqlite3.connect(self.dbpath) as db:
            db.execute("INSERT INTO speckit_fixture_orders VALUES (?,?)",(self.spec["owner"],"user-owned now"))
        with self.assertRaises(ValueError):
            d.check_completion(self.root,self.run,self.spec,self.contract,{})


if __name__=="__main__":
    unittest.main()
