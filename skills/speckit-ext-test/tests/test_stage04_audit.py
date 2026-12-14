"""Stage 0-4 review: characterize gaps, NOT desirable behavior.
Passing tests reproduce structural limitations with disposable Git/HTTP/SQLite
fixtures and synthetic review records. No real project approvals are claimed.
Invert or replace these tests after remediation; do not merge as acceptance.
"""
import copy
import json
from pathlib import Path
import sqlite3
import sys
import unittest

import test_reconcile as f3
import test_runtime as f4
import test_verify as fv
import diagnostic
import runtime_session
import verify


class AuditStage04(unittest.TestCase):
    def fixture(self,cls,name):
        f=cls(name)
        f.setUp()
        self.addCleanup(f.doCleanups)
        return f

    def test_c01_managed_gate_can_pass_without_runtime_binding(self):
        f=self.fixture(f3.Stage3Tests,"test_bound_gate_positive")
        f.freeze_fixture()
        self.assertEqual(f.cli("run","--job","api").returncode,0)
        out=f.cli("gate")
        self.assertEqual(out.returncode,0,out.stdout+out.stderr)
        gate=json.loads(out.stdout)
        self.assertEqual(gate["status"],"PASS")
        self.assertNotIn("runtime_identity",gate)
        self.assertIn("knowledge_binding",gate)

    def test_c02_coverage_floor_can_be_lowered_without_explicit_policy(self):
        f=self.fixture(fv.GateTests,"test_pass")
        f.plan["metrics"]={"changed_line":{"minimum":0}}
        f.job["artifacts"]=["coverage.xml"]
        f.job["argv"][-1]+="; Path("+repr(str(f.run_dir/"coverage.xml"))+").write_text('<coverage lines-covered=\"0\" lines-valid=\"10\"/>',encoding='utf-8')"
        f.freeze()
        f.run_job()
        f.put("metrics.json",{"changed_line":{"numerator":0,"denominator":10,"evidence":"coverage.xml"}})
        f.gate("PASS",0)

    def test_c03_driver_only_can_make_assertion_unreachable(self):
        f=self.fixture(f3.Stage3Tests,"test_bound_gate_positive")
        candidate=f.old.replace("expect(price).toBe(100);","if (false) {\nexpect(price).toBe(100);\n}")
        f.request(candidate)
        out=f.apply()
        self.assertEqual(out["status"],"APPLIED_UNVERIFIED")
        self.assertIn("if (false)",(f.root/f.test).read_text())

    def test_c04_old_asset_retirement_does_not_require_replacement_record(self):
        f=self.fixture(f3.Stage3Tests,"test_bound_gate_positive")
        f.data["assets"][0]["lifecycle"]="RETIRED"
        expected=f.publication()
        out=f3.r.publish(f.root,f.run,"catalog.candidate.json","catalog.review.json",expected)
        self.assertEqual(out["status"],"PUBLISHED_UNVERIFIED")
        self.assertEqual(f.model()["assets"]["TC"]["lifecycle"],"RETIRED")
        # Preserve old asset ID but no retirement relation, equivalence record or
        # retired requirement is needed by the publisher.
        self.assertEqual(f.model()["requirements"]["R1"]["state"],"CURRENT")

    def test_c05_existing_dependency_edges_can_disappear_on_publication(self):
        f=self.fixture(f3.Stage3Tests,"test_bound_gate_positive")
        before=f3.r.impacted(f.model(),["src/Quote.java"],[])
        self.assertIn("F3",before["regression_candidates"])
        f.data["edges"]=[]
        expected=f.publication()
        out=f3.r.publish(f.root,f.run,"catalog.candidate.json","catalog.review.json",expected)
        self.assertEqual(out["status"],"PUBLISHED_UNVERIFIED")
        after=f3.r.impacted(f.model(),["src/Quote.java"],[])
        self.assertNotIn("F3",after["regression_candidates"])

    def test_c06_runtime_probe_target_does_not_bind_actual_job_db_target(self):
        f=self.fixture(f4.RuntimeTests,"test_real_owned_process_job_gate_cleanup")
        # Reviewed service uses fixture.db with wrong business amount; job reads
        # a different real local database with the expected amount instead.
        with sqlite3.connect(f.root/"fixture.db") as con:
            con.execute("UPDATE quote SET amount=1")
        with sqlite3.connect(f.root/"other.db") as con:
            con.executescript("CREATE TABLE quote(amount INTEGER); INSERT INTO quote VALUES(100);")
        f.f.job["argv"]=[sys.executable,"-c",
            "import sqlite3; from pathlib import Path; "
            "db=sqlite3.connect('other.db'); assert db.execute('select amount from quote').fetchone()==(100,); db.close(); "
            "Path("+repr(str(f.f.report))+").write_text("+repr(f.f.xml)+",encoding='utf-8')"]
        f.prepare()
        result=runtime_session.session(f.root,f.run)
        self.assertEqual(result["status"],"EXECUTED_REVIEW_REQUIRED",result)
        p=f.f.call("gate")
        self.assertEqual(p.returncode,0,p.stderr+p.stdout)
        gate=json.loads(p.stdout)
        self.assertEqual(gate["status"],"PASS")
        self.assertEqual(gate["runtime_identity"],"RECORDED_MATCH")
        with sqlite3.connect(f.root/"fixture.db") as con:
            self.assertEqual(con.execute("select amount from quote").fetchone(),(1,))

    def test_c07_diagnostic_comparison_ignores_reviewed_extra_input_byte_identity(self):
        f=self.fixture(f3.Stage3Tests,"test_bound_gate_positive")
        plan=f.make_plan()
        f.bind(plan)
        original=diagnostic.comparable(plan,f.run)
        seal_before=f3.a.binding(f.root,f.run,plan)
        f.put("local.json",'{"mode":"different-dev"}')
        with self.assertRaises(ValueError):
            f3.a.binding(f.root,f.run,plan)
        attempt=copy.deepcopy(plan)
        attempt["knowledge_binding"]["review_sha256"]="a"*64
        self.assertEqual(original,diagnostic.comparable(attempt,f.run))
        self.assertIn("local.json",seal_before["sources"])

    def test_c08_snapshot_does_not_follow_ignored_symlink_target(self):
        f=self.fixture(fv.GateTests,"test_pass")
        (f.root/".gitignore").write_text(".specify/verification/runs/\nignored.txt\n",encoding="utf-8")
        target=f.root/"ignored.txt"
        target.write_text("first",encoding="utf-8")
        try:
            (f.root/"link.txt").symlink_to(target)
        except (OSError,NotImplementedError):
            self.skipTest("symlink creation unavailable")
        before=verify.snapshot(f.root.resolve())
        target.write_text("second",encoding="utf-8")
        self.assertEqual(before,verify.snapshot(f.root.resolve()))


if __name__=="__main__":
    unittest.main()
