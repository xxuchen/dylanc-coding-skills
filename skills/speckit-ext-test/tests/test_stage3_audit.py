"""Audit characterization tests. A green result reproduces an unwanted acceptance path.
Synthetic fixtures only; no actual business approval, no production changes.
Do not merge these assertions as desirable behavior; invert them after fixes.
"""
import unittest
import test_reconcile as fixture


class AuditCounterexamples(unittest.TestCase):
    def setUp(self):
        self.f = fixture.Stage3Tests("test_bound_gate_positive")
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)

    def gate(self):
        f=self.f
        f.freeze_fixture()
        job=f.cli("run","--job","api")
        self.assertEqual(job.returncode,0,job.stderr)
        gate=f.cli("gate")
        self.assertEqual(gate.returncode,0,gate.stderr)
        return fixture.json.loads(gate.stdout)

    def test_a01_changed_scope_not_mandatory_at_gate(self):
        f=self.f
        f.put("specs/order/spec.md","FR-004 order status\n")
        f.data["sources"].append(f.src("S4","spec","specs/order/spec.md",1))
        f.data["requirements"].append(f.req("R4","order","CURRENT","S4"))
        f.data["features"][1]["requirements"]=["R4"]
        f.save_catalog()
        f.put("src/New.java",'@GetMapping("/new")\n')
        impact=fixture.r.impacted(f.model(),["src/New.java"],[])
        self.assertTrue(impact["expand_scope"])
        self.assertIn("F2",impact["regression_candidates"])
        gate=self.gate()
        self.assertNotIn("R4",f.plan["requirements"])
        self.assertEqual(gate["status"],"PASS")

    def test_a02_direct_edit_can_bypass_sync_record(self):
        f=self.f
        f.put(f.test,f.old.replace("100","1"))
        f.data["sources"]=[f.src(s["id"],s["kind"],s["path"],s["start_line"])
                           if s["path"]==f.test else s for s in f.data["sources"]]
        f.save_catalog()
        self.assertEqual(list(f.run.glob("asset-change-*.json")),[])
        self.assertEqual(self.gate()["status"],"PASS")

    def test_a03_driver_only_can_comment_out_assertion(self):
        f=self.f
        f.request(f.old.replace("expect(price)","// expect(price)"))
        self.assertEqual(f.apply()["status"],"APPLIED_UNVERIFIED")
        self.assertIn("// expect(price)",(f.root/f.test).read_text())

    def test_a04_added_unrelated_rule_permits_old_assertion_change(self):
        f=self.f
        f.put("specs/tax/spec.md","FR-003 tax applicable\n")
        f.data["sources"].append(f.src("S4","spec","specs/tax/spec.md",1))
        f.data["requirements"].append(f.req("R3","tax","CURRENT","S4"))
        f.data["features"][0]["requirements"].append("R3")
        f.save_catalog()
        f.request(f.old.replace("100","1"),"approved_change",["R1","R2","R3"])
        self.assertEqual(f.apply()["status"],"APPLIED_UNVERIFIED")

    def test_a05_current_rule_can_demote_without_transition(self):
        f=self.f
        f.data["requirements"][0]["state"]="PENDING_IMPLEMENTATION"
        expected=f.publication()
        result=fixture.r.publish(f.root,f.run,"catalog.candidate.json","catalog.review.json",expected)
        self.assertEqual(result["status"],"PUBLISHED_UNVERIFIED")
        effective=fixture.k.effective(f.model(),"release","current")
        self.assertEqual(effective["effective_candidates"],["R2"])

    def test_a06_other_run_pending_not_detected(self):
        f=self.f
        f.put(fixture.r.RUNS+"/interrupted/asset-pending-x.json","{}")
        self.assertEqual(self.gate()["status"],"PASS")

    def test_a07_indexed_native_test_not_required_to_execute(self):
        f=self.f
        self.assertEqual(f.data["assets"][0]["native_key"],"Quote::test")
        gate=self.gate()
        self.assertTrue(all(ref["case"]!="Quote::test" for refs in f.plan["requirements"].values() for ref in refs))
        self.assertEqual(gate["status"],"PASS")

    def test_a08_review_scope_not_bound_to_git_comparison(self):
        f=self.f
        plan=f.make_plan()
        f.bind(plan)
        original=fixture.a.binding(f.root,f.run,plan)
        plan["baseline"]="unrelated ref"
        self.assertEqual(fixture.a.binding(f.root,f.run,plan),original)

    def test_a09_retired_feature_deleted_source_cannot_publish(self):
        f=self.f
        f.data["features"][2]["lifecycle"]="RETIRED"
        (f.root/"src/Bol.java").unlink()
        expected=f.publication()
        with self.assertRaises(ValueError):
            fixture.r.publish(f.root,f.run,"catalog.candidate.json","catalog.review.json",expected)


if __name__=="__main__":
    unittest.main()
