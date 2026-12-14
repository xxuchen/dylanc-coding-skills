"""Batch transaction mechanics using disposable Git fixture repositories."""
import unittest
from unittest.mock import patch
import test_reconcile as fixture
import asset_batch as b


class BatchTests(unittest.TestCase):
    def setUp(self):
        self.f=fixture.Stage3Tests("test_bound_gate_positive")
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.r=fixture.r

    def prepare(self):
        f=self.f
        f.request(f.old.replace("'old'","'new'"))
        first=self.r.read_json(f.run/"asset.request.json")
        first_review=self.r.read_json(f.run/"asset.review.json")
        candidate=f.run/"asset2.candidate.txt"
        candidate.write_text("test('new',()=>expect(1).toBe(1));\n",encoding="utf-8")
        second=dict(first,id="change2",path="tests/new.spec.ts",action="new_test",before_sha256=None,
                    candidate=candidate.name,candidate_sha256=self.r.digest(candidate),obligations=["R1"])
        self.r.write_new(f.run/"asset2.request.json",second)
        second_review=dict(first_review,request_sha256=self.r.digest(f.run/"asset2.request.json"))
        self.r.write_new(f.run/"asset2.review.json",second_review)
        items=[]
        for prefix in ("asset","asset2"):
            req=prefix+".request.json"
            rev=prefix+".review.json"
            items.append({"request":req,"review":rev,"request_sha256":self.r.digest(f.run/req),
                          "review_sha256":self.r.digest(f.run/rev)})
        self.r.write_new(f.run/"batch.request.json",{"schema_version":1,"id":"batch1","items":items})
        self.r.write_new(f.run/"batch.review.json",{"schema_version":1,"batch_sha256":self.r.digest(f.run/"batch.request.json"),
            "reviewer":"fixture","provenance":"synthetic","decision":"APPROVED","reason":"fixture batch",
            "evidence":"asset-review.md","evidence_sha256":self.r.digest(f.run/"asset-review.md"),"batch_coverage_reviewed":True})

    def apply(self):
        return b.apply(self.f.root,self.f.run,"batch.request.json","batch.review.json")

    def interrupt(self):
        self.prepare()
        with patch.object(self.r,"atomic_create",side_effect=OSError("synthetic disk failure")):
            with self.assertRaises(OSError):
                self.apply()

    def review_rollback(self):
        f=self.f
        pending=f.run/"asset-pending-batch-batch1.json"
        observed={p:b.digest_or_none(f.root/p) for p in (f.test,"tests/new.spec.ts")}
        self.r.write_new(f.run/"batch.recover.json",{"schema_version":1,"pending_sha256":self.r.digest(pending),
             "observed":observed,"action":"rollback","reviewer":"fixture","provenance":"synthetic",
             "decision":"APPROVED","reason":"reviewed rollback","evidence":"asset-review.md",
             "evidence_sha256":self.r.digest(f.run/"asset-review.md")})

    def test_batch_success(self):
        f=self.f
        self.prepare()
        out=self.apply()
        self.assertEqual(out["records"],2)
        self.assertIn("'new'",(f.root/f.test).read_text())
        self.assertTrue((f.root/"tests/new.spec.ts").is_file())
        self.assertTrue((f.run/"asset-change-change1.json").is_file())
        self.assertTrue((f.run/"asset-change-change2.json").is_file())
        self.assertFalse(self.r.workspace_pending(f.root))

    def test_bad_second_request_preflight_does_not_modify_first(self):
        f=self.f
        self.prepare()
        (f.run/"asset2.candidate.txt").write_text("changed",encoding="utf-8")
        with self.assertRaises(ValueError):
            self.apply()
        self.assertEqual((f.root/f.test).read_text(),f.old)
        self.assertFalse(self.r.workspace_pending(f.root))

    def test_partial_batch_blocks_and_reviewed_rollback_restores(self):
        f=self.f
        self.interrupt()
        self.assertTrue(self.r.workspace_pending(f.root))
        self.assertIn("'new'",(f.root/f.test).read_text())
        self.review_rollback()
        result=b.recover(f.root,f.run,"batch1","batch.recover.json")
        self.assertEqual(result["status"],"RECOVERED_ROLLED_BACK")
        self.assertEqual((f.root/f.test).read_text(),f.old)
        self.assertFalse((f.root/"tests/new.spec.ts").exists())
        self.assertFalse(self.r.workspace_pending(f.root))
        self.assertTrue((f.run/result["record"]).is_file())

    def test_unknown_user_bytes_prevent_batch_rollback(self):
        f=self.f
        self.interrupt()
        f.put(f.test,"user edits\n")
        self.review_rollback()
        with self.assertRaises(ValueError):
            b.recover(f.root,f.run,"batch1","batch.recover.json")
        self.assertEqual((f.root/f.test).read_text(),"user edits\n")
        self.assertTrue(self.r.workspace_pending(f.root))


if __name__=="__main__":
    unittest.main()
