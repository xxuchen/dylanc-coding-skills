import copy
import unittest
from score import score


def record(status, detected, covered, tokens, product=False, evidence=True, browser=True):
    return {"status":status,"detected":detected,"covered":covered,"tokens":tokens,
            "reported_product_defect":product,"mandatory_evidence_ok":evidence,"browser_ok":browser,
            "evidence_ref":"synthetic-only:evidence", "usage_ref":"synthetic-only:usage", "wall_ms":100,"interventions":0}


def example():
    def pair(id_, truth, old, new):
        return {"case_id":id_,"replicate":1,"host":"SYNTHETIC","model":"SYNTHETIC",
                "environment":"SYNTHETIC","snapshot":"SYNTHETIC","task_ref":"synthetic-only:task",
                "oracle_ref":"synthetic-only:oracle","phase":"incremental","truth_defects":truth,
                "required_obligations":["R1"],"browser_required":True,"old":old,"new":new}
    return {"schema_version":1,"synthetic":True,"pairs":[
        pair("defect",["D1"],record("PASS",[],["R1"],100),record("FAIL",["D1"],["R1"],20,True)),
        pair("clean",[],record("PASS",[],["R1"],100),record("PASS",[],["R1"],20))]}


class Tests(unittest.TestCase):
    def get(self,d): return score(d)["aggregate_descriptive"]
    def test_synthetic_never_release(self):
        r=score(example())
        self.assertEqual(r["assessment"],"SYNTHETIC_ONLY")
        self.assertFalse(r["release_authorized"])
        self.assertTrue(r["aggregate_descriptive"]["all_point_checks_met"])
    def test_actual_tokens(self): self.assertEqual(self.get(example())["incremental_token_ratio"], .2)
    def test_unknown_tokens(self):
        d=example(); d["pairs"][0]["new"]["tokens"]=None
        self.assertIsNone(self.get(d)["incremental_token_ratio"])
    def test_blocked_defect_is_miss(self):
        d=example(); d["pairs"][0]["new"]=record("BLOCKED",[],[],20,evidence=False,browser=False)
        self.assertEqual(self.get(d)["quality"]["new"]["missed"],1)
    def test_clean_blocked_not_improvement(self):
        d=example(); d["pairs"][1]["new"]=record("BLOCKED",[],[],20,evidence=False,browser=False)
        self.assertFalse(self.get(d)["point_estimate_checks_only"]["no_reduced_clean_valid_pass"])
    def test_wrong_pass_missing_evidence(self):
        d=example(); d["pairs"][1]["new"]["browser_ok"]=False
        self.assertEqual(self.get(d)["quality"]["new"]["false_pass"],1)
    def test_zero_baseline_miss_undefined(self):
        d=example(); d["pairs"][0]["old"]=record("FAIL",["D1"],["R1"],100,True)
        self.assertIsNone(self.get(d)["miss_rate_ratio"])
    def test_duplicate_pair_rejected(self):
        d=example(); d["pairs"].append(copy.deepcopy(d["pairs"][0]))
        with self.assertRaises(ValueError): score(d)
    def test_unmatched_detected_id_rejected(self):
        d=example(); d["pairs"][0]["new"]["detected"]=["invented"]
        with self.assertRaises(ValueError): score(d)
    def test_token_evidence_required(self):
        d=example(); d["pairs"][0]["new"].pop("usage_ref")
        with self.assertRaises(ValueError): score(d)
    def test_init_cost_counts(self):
        d=example(); r=copy.deepcopy(d["pairs"][1]); r.update(case_id="init",phase="init",truth_defects=[],required_obligations=[],browser_required=False)
        r["old"]=record("READY",[],[],5); r["new"]=record("READY",[],[],100); d["pairs"].append(r)
        self.assertAlmostEqual(self.get(d)["lifecycle_token_ratio"],140/205)
    def test_clean_false_positive(self):
        d=example(); d["pairs"][1]["new"]=record("FAIL",[],["R1"],20,True)
        self.assertEqual(self.get(d)["quality"]["new"]["false_positive_clean"],1)
    def test_known_product_defect_wrong_pass(self):
        d=example(); d["pairs"][0]["new"]["status"]="PASS"
        self.assertEqual(self.get(d)["quality"]["new"]["false_pass"],1)
    def test_not_run_coverage_rejected(self):
        d=example(); d["pairs"][0]["new"]["status"]="NOT_RUN"
        with self.assertRaises(ValueError): score(d)


if __name__ == "__main__": unittest.main()
