"""Local design reuse/assembly tests; synthetic reviewers and real HTTP fixture."""
import copy
import json
import unittest

import test_maintain
import design_docs as d
import reconcile as r
from design_fixture import approve_fixture_quality


class ReuseTests(unittest.TestCase):
    def setUp(self):
        self.f=test_maintain.MaintenanceTests("test_actual_operation_history_and_stale_invalidation")
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.f.configure()
        self.f.execute()
        self.root=self.f.root
        self.origin=self.f.run
        self.run=self.root/r.RUNS/"next-design"
        self.run.mkdir()
        self.plan=copy.deepcopy(self.f.plan)

    def candidate(self):
        p=self.run/"plan.json"
        p.write_text(json.dumps(self.plan),encoding="utf-8")
        return d.reuse_candidates(self.root,self.origin,self.run,self.plan)

    def test_reuse_extracts_design_without_approval(self):
        result=self.candidate()
        self.assertEqual(result["reusable"],1,result)
        data=r.read_json(self.run/"design.reuse.json")
        self.assertEqual(data["runtime_status"],"NOT_RUN")
        self.assertNotIn("review",data)
        self.assertEqual(set(data["reusable_candidates"]),{"TC"})
        self.assertFalse((self.run/"test-matrix.json").exists())
        self.assertFalse((self.run/"freeze.json").exists())

    def test_pre_design_reuse_needs_no_current_plan(self):
        result=d.reuse_candidates(self.root,self.origin,self.run,target="F1")
        self.assertEqual(result["reusable"],1,result)
        self.assertEqual(result["phase"],"PRE_DESIGN")
        self.assertIsNone(result["remaining_obligation_cases"])
        self.assertFalse((self.run/"plan.json").exists())
        data=r.read_json(self.run/"design.reuse.json")
        self.assertIsNone(data["current_plan_sha256"])
        self.assertNotIn("review",data)
        self.assertEqual(data["runtime_status"],"NOT_RUN")

    def test_pre_design_changed_authority_not_reused(self):
        self.f.put("spec.md","FR: quote amount is 200\n")
        result=d.reuse_candidates(self.root,self.origin,self.run,target="F1")
        self.assertEqual(result["reusable"],0)
        self.assertEqual(result["not_reused"],1)

    def test_unrelated_new_file_can_reuse_candidate_not_gate(self):
        self.f.put("unrelated.txt","another feature changed\n")
        result=self.candidate()
        self.assertEqual(result["reusable"],1,result)
        self.assertEqual(result["runtime_status"],"NOT_RUN")

    def test_new_case_is_explicitly_remaining(self):
        self.plan["scenarios"]["new-case"]=[{"job":"api","case":"Demo::new"}]
        result=self.candidate()
        self.assertEqual(result["reusable"],1,result)
        self.assertEqual(result["remaining_obligation_cases"],1)

    def test_changed_authority_never_reused(self):
        self.f.put("spec.md","FR: quote amount is 200\n")
        result=self.candidate()
        self.assertEqual(result["reusable"],0)
        self.assertEqual(result["not_reused"],1)

    def test_changed_obligation_mapping_never_reused(self):
        self.plan["scenarios"]["NEW"]=[self.f.ref]
        result=self.candidate()
        self.assertEqual(result["reusable"],0)

    def test_prior_raw_artifact_tamper_blocks(self):
        (self.origin/"operation.json").write_text("{}",encoding="utf-8")
        with self.assertRaises(ValueError):
            self.candidate()

    def test_assemble_derives_mappings_and_preserves_existing_plan(self):
        matrix=r.read_json(self.origin/"test-matrix.json")
        r.write_new(self.run/"test-matrix.json",matrix)
        # Assembly inputs are independently provided; no approval is created.
        base=copy.deepcopy(self.plan)
        for g in ("requirements","scenarios","regressions"):
            base.pop(g)
        # This is a new lightweight plan. Its three metrics are deliberately
        # inapplicable to the assembly-only fixture and receive explicit
        # synthetic fixture approval; production runs cannot inherit it.
        for key in ("knowledge_binding","runtime_binding","maintenance","quality_policy"):
            base.pop(key,None)
        approve_fixture_quality(self.run,base)
        r.write_new(self.run/"plan.base.json",base)
        result=d.assemble(self.root,self.run)
        self.assertEqual(result["status"],"ASSEMBLED_NOT_FROZEN")
        assembled=r.read_json(self.run/"plan.json")
        for g in ("requirements","scenarios","regressions"):
            self.assertEqual(assembled[g],self.plan[g])
        with self.assertRaises(FileExistsError):
            d.assemble(self.root,self.run)
        self.assertFalse((self.run/"freeze.json").exists())


if __name__=="__main__":
    unittest.main()
