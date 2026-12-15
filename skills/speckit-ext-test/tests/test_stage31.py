"""Regression tests derived from the nine independently reproduced stage-3 gaps.
Synthetic review metadata tests structure; it is not actual independent approval.
"""
import json
import unittest
from unittest.mock import patch
import test_reconcile as fixture


class Stage31Tests(unittest.TestCase):
    def setUp(self):
        self.f=fixture.Stage3Tests("test_bound_gate_positive")
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.r=fixture.r
        self.a=fixture.a

    def prepared(self):
        f=self.f
        plan=f.make_plan()
        f.bind(plan)
        return plan

    def reject_freeze(self,plan):
        f=self.f
        fixture.prepare_design(f.root,f.run,plan,"specs/quote/spec.md")
        self.r.write_new(f.run/"plan.json",plan)
        result=f.cli("freeze")
        self.assertEqual(result.returncode,2,result.stdout+result.stderr)
        self.assertFalse((f.run/"freeze.json").exists())

    def test_a01_impact_candidate_obligation_cannot_be_omitted(self):
        f=self.f
        f.put("specs/order/spec.md","FR-004 order status\n")
        f.data["sources"].append(f.src("S4","spec","specs/order/spec.md",1))
        f.data["requirements"].append(f.req("R4","order","CURRENT","S4"))
        f.data["features"][1]["requirements"]=["R4"]
        f.save_catalog()
        f.put("src/New.java",'@GetMapping("/new")\n')
        plan=self.prepared()
        self.assertIn("R4",self.r.read_json(f.run/"scope.facts.json")["required_requirements"])
        self.reject_freeze(plan)

    def test_a02_direct_edit_cannot_bypass_review(self):
        f=self.f
        f.put(f.test,f.old.replace("100","1"))
        f.data["sources"]=[f.src(s["id"],s["kind"],s["path"],s["start_line"])
                           if s["path"]==f.test else s for s in f.data["sources"]]
        f.save_catalog()
        plan=self.prepared()
        self.assertIn(f.test,self.r.read_json(f.run/"scope.facts.json")["test_changes"])
        self.reject_freeze(plan)

    def test_a03_driver_only_cannot_comment_assertion(self):
        f=self.f
        f.request(f.old.replace("expect(price)","// expect(price)"))
        with self.assertRaises(ValueError):
            f.apply()
        self.assertEqual((f.root/f.test).read_text(),f.old)

    def test_a03_block_comment_cannot_preserve_assertion(self):
        f=self.f
        f.request(f.old.replace("expect(price).toBe(100);","/*\nexpect(price).toBe(100);\n*/"))
        with self.assertRaises(ValueError):
            f.apply()

    def test_a04_unrelated_approved_rule_cannot_change_old_assertion(self):
        f=self.f
        f.put("specs/tax/spec.md","FR-003 tax applicable\n")
        f.data["sources"].append(f.src("S4","spec","specs/tax/spec.md",1))
        f.data["requirements"].append(f.req("R3","tax","CURRENT","S4"))
        f.data["features"][0]["requirements"].append("R3")
        f.save_catalog()
        f.request(f.old.replace("100","1"),"approved_change",["R1","R2","R3"])
        with self.assertRaises(ValueError):
            f.apply()

    def test_a04_approved_price_change_cannot_change_currency(self):
        f=self.f
        f.data["requirements"].append(f.req("R3","price","PENDING_IMPLEMENTATION","S3",
                                          [{"kind":"supersedes","target":"R1"}]))
        f.data["features"][0]["requirements"].append("R3")
        f.save_catalog()
        f.request(f.old.replace("100","90").replace("USD","EUR"),"approved_change",["R2","R3"])
        with self.assertRaises(ValueError):
            f.apply()

    def test_a05_current_rule_cannot_be_demoted(self):
        f=self.f
        f.data["requirements"][0]["state"]="PENDING_IMPLEMENTATION"
        expected=f.publication()
        with self.assertRaises(ValueError):
            self.r.publish(f.root,f.run,"catalog.candidate.json","catalog.review.json",expected)

    def test_a05_manual_catalog_demotion_blocks(self):
        f=self.f
        f.data["requirements"][0]["state"]="PENDING_IMPLEMENTATION"
        f.save_catalog()
        with self.assertRaises(ValueError):
            self.prepared()

    def test_a06_other_run_pending_blocks_freeze(self):
        f=self.f
        plan=self.prepared()
        f.put(self.r.RUNS+"/interrupted/asset-pending-x.json","{}")
        self.reject_freeze(plan)

    def test_a07_native_asset_must_be_scheduled(self):
        f=self.f
        f.data["assets"][0]["native_key"]="Quote::test"
        f.save_catalog()
        self.reject_freeze(self.prepared())

    def test_a08_baseline_review_cannot_be_reused(self):
        f=self.f
        f.put("src/New.java","class New {}")
        f.git("add","src/New.java")
        f.git("commit","-qm","second commit")
        plan=self.prepared()
        plan["baseline"]=self.r.head(f.root)
        self.reject_freeze(plan)

    def test_a09_retired_feature_archived_source_allows_deletion(self):
        f=self.f
        f.data["features"][2]["lifecycle"]="RETIRED"
        source=next(x for x in f.data["sources"] if x["id"]=="I3")
        source["revision"]=f.base
        (f.root/"src/Bol.java").unlink()
        expected=f.publication()
        result=self.r.publish(f.root,f.run,"catalog.candidate.json","catalog.review.json",expected)
        self.assertEqual(result["status"],"PUBLISHED_UNVERIFIED")
        self.assertEqual(f.model()["source_states"]["I3"],"SOURCE_MATCH")

    def test_a09_active_feature_cannot_hide_deleted_source_as_history(self):
        f=self.f
        source=next(x for x in f.data["sources"] if x["id"]=="I3")
        source["revision"]=f.base
        (f.root/"src/Bol.java").unlink()
        with self.assertRaises(ValueError):
            fixture.k.validate(f.root,f.data)

    def test_recovery_closes_reviewed_before_state_without_edit(self):
        f=self.f
        f.request(f.old.replace("'old'","'new'"))
        with patch.object(self.r,"atomic_bytes",side_effect=OSError("synthetic disk failure")):
            with self.assertRaises(OSError):
                f.apply()
        pending=f.run/"asset-pending-change1.json"
        evidence=f.run/"recovery-evidence.md"
        evidence.write_text("Synthetic inspected old bytes",encoding="utf-8")
        self.r.write_new(f.run/"recovery.json",{"schema_version":1,"pending_sha256":self.r.digest(pending),
            "observed_sha256":self.r.digest(f.root/f.test),"reviewer":"fixture","provenance":"synthetic independent review",
            "decision":"APPROVED","reason":"old bytes confirmed","evidence":evidence.name,
            "evidence_sha256":self.r.digest(evidence)})
        result=self.a.recover(f.root,f.run,"change1","recovery.json")
        self.assertEqual(result["status"],"RECOVERED_NOT_APPLIED")
        self.assertFalse(pending.exists())
        self.assertEqual((f.root/f.test).read_text(),f.old)
        self.assertTrue((f.run/result["record"]).is_file())

    def test_recovery_preserves_unknown_user_bytes_and_pending_journal(self):
        f=self.f
        f.request(f.old.replace("'old'","'new'"))
        with patch.object(self.r,"atomic_bytes",side_effect=OSError("synthetic disk failure")):
            with self.assertRaises(OSError):
                f.apply()
        f.put(f.test,"user-owned edit\\n")
        pending=f.run/"asset-pending-change1.json"
        evidence=f.run/"recovery-evidence.md"
        evidence.write_text("Synthetic inspected unexpected user bytes",encoding="utf-8")
        self.r.write_new(f.run/"recovery.json",{"schema_version":1,"pending_sha256":self.r.digest(pending),
            "observed_sha256":self.r.digest(f.root/f.test),"reviewer":"fixture","provenance":"synthetic independent review",
            "decision":"APPROVED","reason":"unexpected bytes reviewed","evidence":evidence.name,
            "evidence_sha256":self.r.digest(evidence)})
        with self.assertRaisesRegex(ValueError,"unknown user modification"):
            self.a.recover(f.root,f.run,"change1","recovery.json")
        self.assertTrue(pending.exists())
        self.assertEqual((f.root/f.test).read_text(), "user-owned edit\\n")

    def test_recovery_rejects_tampered_review_evidence(self):
        f=self.f
        f.request(f.old.replace("'old'","'new'"))
        with patch.object(self.r,"atomic_bytes",side_effect=OSError("synthetic disk failure")):
            with self.assertRaises(OSError):
                f.apply()
        pending=f.run/"asset-pending-change1.json"
        evidence=f.run/"recovery-evidence.md"
        evidence.write_text("Synthetic inspected old bytes",encoding="utf-8")
        self.r.write_new(f.run/"recovery.json",{"schema_version":1,"pending_sha256":self.r.digest(pending),
            "observed_sha256":self.r.digest(f.root/f.test),"reviewer":"fixture","provenance":"synthetic independent review",
            "decision":"APPROVED","reason":"old bytes confirmed","evidence":evidence.name,
            "evidence_sha256":self.r.digest(evidence)})
        evidence.write_text("tampered",encoding="utf-8")
        with self.assertRaisesRegex(ValueError,"missing or changed independent review evidence"):
            self.a.recover(f.root,f.run,"change1","recovery.json")
        self.assertTrue(pending.exists())
        self.assertEqual((f.root/f.test).read_text(),f.old)


if __name__=="__main__":
    unittest.main()
