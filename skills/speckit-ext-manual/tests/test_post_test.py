"""Exercise opt-in dispatch mechanics with synthetic acceptance receipts."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import manual
import post_test
from test_test_evidence import BindingTests as BaseBindingFixture

class PostTestTests(BaseBindingFixture):
    def enable(self,excluded=None):
        self.m.cfg.update(auto=True,post_test_auto=True,post_test_targets={"order":["001"]},
                          excluded_specs=excluded or [])
        manual.atomic(self.m.cfg_path,manual.jbytes(self.m.cfg))
    def test_default_off_no_write(self):
        self.fixture()
        self.assertEqual("SKIPPED_POLICY",post_test.begin(self.m,"run-1","order")["status"])
        self.assertFalse(post_test.state_path(self.m,"run-1").exists())
    def test_excluded_and_unknown_target(self):
        self.enable(["001"])
        self.fixture()
        self.assertEqual("SKIPPED_POLICY",post_test.begin(self.m,"run-1","order")["status"])
        with self.assertRaises(ValueError):
            post_test.begin(self.m,"run-1","unknown")
    def test_fail_blocked_never_dispatch(self):
        self.enable()
        for status in ("FAIL","BLOCKED"):
            self.fixture(status)
            with self.assertRaises(ValueError):
                post_test.begin(self.m,"run-1","order")
        self.assertFalse(post_test.state_path(self.m,"run-1").exists())
    def test_claim_no_replay_and_reviewed_no_impact(self):
        self.enable()
        self.fixture()
        self.assertEqual("READY_FOR_MANUAL",post_test.begin(self.m,"run-1","order")["status"])
        self.assertEqual("BLOCKED_IN_PROGRESS",post_test.begin(self.m,"run-1","order")["status"])
        proof=self.m.meta/"impact.md"
        proof.write_text("Synthetic fixture no-impact review only",encoding="utf-8")
        outcome={"reviewed":True,"reviewer":"synthetic-fixture","result":"NO_IMPACT",
                 "impact_evidence":{"path":proof.relative_to(self.root).as_posix(),"sha256":manual.sha(proof.read_bytes())}}
        self.assertEqual("COMPLETED",post_test.complete(self.m,"run-1","order",outcome)["status"])
        self.assertEqual("ALREADY_COMPLETED",post_test.begin(self.m,"run-1","order")["status"])
        proof.write_text("changed",encoding="utf-8")
        with self.assertRaises(ValueError):
            post_test.begin(self.m,"run-1","order")
    def test_required_formats_and_scope(self):
        self.enable()
        self.fixture()
        post_test.begin(self.m,"run-1","order")
        self.m.apply({"changes":[{"action":"add","id":"order","entry":{
            "module":"orders","title":"Order","role":"customer","lang":"en","specs":["001"],
            "routes":["/orders"],"version":"1","release":"1","code_ref":"fixture"},"markdown":"# Order"}]})
        proof=self.m.meta/"impact.md"
        proof.write_text("Synthetic impact review",encoding="utf-8")
        outcome={"reviewed":True,"reviewer":"fixture","result":"REVIEWED_MANUAL","chapter_ids":["order"],
                 "impact_evidence":{"path":proof.relative_to(self.root).as_posix(),"sha256":manual.sha(proof.read_bytes())},
                 "manifests":{}}
        with self.assertRaises(ValueError):
            post_test.complete(self.m,"run-1","order",outcome)
        self.assertEqual("IN_PROGRESS",manual.read_json(post_test.state_path(self.m,"run-1"))["status"])
        # Simulated manifest checks isolate routing; actual render gate tests are separate.
        path=self.m.meta/"delivery-reviews/demo/manifest.json"
        manual.atomic(path,manual.jbytes({"format":"md","test_scope":["run-1","order"],"chapters":{"order":"fixture"}}))
        outcome["manifests"]={"md":path.relative_to(self.root).as_posix()}
        with patch("delivery_review.check",return_value={"status":"REVIEWED_PENDING_HANDOFF"}) as gate:
            self.assertEqual("COMPLETED",post_test.complete(self.m,"run-1","order",outcome)["status"])
            gate.assert_called_once()

# Avoid unittest discovering the imported base class a second time.
del BaseBindingFixture

if __name__=="__main__":
    unittest.main()
