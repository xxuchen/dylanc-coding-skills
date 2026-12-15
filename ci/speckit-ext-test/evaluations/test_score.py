import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from score import OLD_BASELINE_COMMIT, canonical_sha, paired_cluster_bootstrap, score, validate


def record(status, detected, covered, tokens, product=False, evidence=True, browser=True):
    return {"status":status,"detected":detected,"covered":covered,"tokens":tokens,
            "reported_product_defect":product,"mandatory_evidence_ok":evidence,"browser_ok":browser,
            "evidence_ref":"synthetic-only:evidence", "usage_ref":"synthetic-only:usage", "wall_ms":100,"interventions":0}


def set_synthetic_pair_id(row):
    row["capture_pair_id"] = "synthetic-only:" + row["case_id"] + ":replicate-" + str(row["replicate"])


def example():
    def pair(id_, truth, old, new):
        return {"case_id":id_,"replicate":1,"host":"SYNTHETIC","model":"SYNTHETIC",
                "environment":"SYNTHETIC","host_version":"SYNTHETIC","snapshot":"SYNTHETIC","task_ref":"synthetic-only:task",
                "oracle_ref":"synthetic-only:oracle","capture_pair_id":"synthetic-only:"+id_,
                "capture_pair_ref":"synthetic-only:pair","capture_pair_sha256":"f"*64,
                "project_commit":"1"*40,"project_content_sha256":"c"*64,"task_sha256":"a"*64,
                "phase":"incremental","truth_defects":truth,
                "required_obligations":["R1"],"browser_required":True,"old":old,"new":new}
    return {"schema_version":3,"synthetic":True,"pairs":[
        pair("defect",["D1"],record("PASS",[],["R1"],100),record("FAIL",["D1"],["R1"],20,True)),
        pair("clean",[],record("PASS",[],["R1"],100),record("PASS",[],["R1"],20))]}


class Tests(unittest.TestCase):
    def get(self,d): return score(d)["aggregate_descriptive"]
    def real_data(self):
        data=example()
        data["synthetic"]=False
        root=Path(tempfile.mkdtemp())
        for row in data["pairs"]:
            context={
                "case_id":row["case_id"],"host":row["host"],
                "host_version":row["host_version"],"model":row["model"],
                "environment":row["environment"],"replicate":row["replicate"],
                "project_commit":row["project_commit"],
                "project_content_sha256":row["project_content_sha256"],
                "task_sha256":row["task_sha256"],
            }
            old_skill={"skill_commit":OLD_BASELINE_COMMIT,"skill_content_sha256":"b"*64}
            new_skill={"skill_commit":"2"*40,"skill_content_sha256":"d"*64}
            pair_id=canonical_sha({
                "context":context,
                "old_skill":{"commit":old_skill["skill_commit"],"content_sha256":old_skill["skill_content_sha256"]},
                "new_skill":{"commit":new_skill["skill_commit"],"content_sha256":new_skill["skill_content_sha256"]},
            })
            row["capture_pair_id"]=pair_id
            manifest={"schema_version":1,"status":"MATCHED_CAPTURE_ONLY",
                      "pair_id":pair_id,"context":context,"old":old_skill,"new":new_skill}
            path=root/(row["case_id"]+".json")
            raw=(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n").encode("utf-8")
            path.write_bytes(raw)
            row["capture_pair_ref"]=path.name
            row["capture_pair_sha256"]=hashlib.sha256(raw).hexdigest()
        self.addCleanup(lambda: __import__("shutil").rmtree(root, ignore_errors=True))
        return data,root

    def test_real_score_validates_pair_manifest_and_context(self):
        data,root=self.real_data()
        result=score(data,root)
        self.assertFalse(result["synthetic"])
        self.assertFalse(result["release_authorized"])

    def test_real_score_requires_evidence_root(self):
        data,_=self.real_data()
        with self.assertRaisesRegex(ValueError,"evidence root required"):
            score(data)

    def test_real_score_rejects_pair_digest_mismatch(self):
        data,root=self.real_data()
        data["pairs"][0]["capture_pair_sha256"]="0"*64
        with self.assertRaisesRegex(ValueError,"digest mismatch"):
            score(data,root)

    def test_real_score_rejects_pair_id_mismatch(self):
        data,root=self.real_data()
        manifest_path=root/data["pairs"][0]["capture_pair_ref"]
        manifest=json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["pair_id"]="wrong-pair"
        raw=(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n").encode("utf-8")
        manifest_path.write_bytes(raw)
        data["pairs"][0]["capture_pair_sha256"]=hashlib.sha256(raw).hexdigest()
        with self.assertRaisesRegex(ValueError,"fingerprint mismatch"):
            score(data,root)

    def test_real_score_rejects_unpinned_old_skill(self):
        data,root=self.real_data()
        manifest_path=root/data["pairs"][0]["capture_pair_ref"]
        manifest=json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["old"]["skill_commit"]="9"*40
        raw=(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n").encode("utf-8")
        manifest_path.write_bytes(raw)
        data["pairs"][0]["capture_pair_sha256"]=hashlib.sha256(raw).hexdigest()
        with self.assertRaisesRegex(ValueError,"pinned old/new Skill commits"):
            score(data,root)

    def test_real_score_rejects_context_mismatch(self):
        data,root=self.real_data()
        data["pairs"][0]["host_version"]="different-version"
        with self.assertRaisesRegex(ValueError,"context does not match"):
            score(data,root)

    def test_real_score_rejects_path_escape(self):
        data,root=self.real_data()
        data["pairs"][0]["capture_pair_ref"]="../outside.json"
        with self.assertRaisesRegex(ValueError,"must stay inside"):
            score(data,root)

    def test_evaluation_top_level_must_be_object(self):
        with self.assertRaisesRegex(ValueError, "evaluation input must be an object"):
            score([])

    def test_unhashable_phase_rejected_as_validation_error(self):
        d=example(); d["pairs"][0]["phase"]=[]
        with self.assertRaisesRegex(ValueError, "invalid phase"):
            score(d)

    def test_unhashable_status_rejected_as_validation_error(self):
        d=example(); d["pairs"][0]["old"]["status"]=[]
        with self.assertRaisesRegex(ValueError, "invalid status"):
            score(d)

    def test_capture_pair_provenance_required(self):
        d=example(); d["pairs"][0].pop("capture_pair_id")
        with self.assertRaisesRegex(ValueError, "capture-pair provenance"):
            score(d)

    def test_capture_pair_ids_must_be_unique(self):
        d=example(); d["pairs"][1]["capture_pair_id"]=d["pairs"][0]["capture_pair_id"]
        with self.assertRaisesRegex(ValueError, "duplicate capture_pair_id"):
            score(d)

    def test_pair_must_be_object(self):
        d=example(); d["pairs"][0]=[]
        with self.assertRaisesRegex(ValueError, "pair must be an object"):
            score(d)

    def test_arm_must_be_object(self):
        d=example(); d["pairs"][0]["old"]=[]
        with self.assertRaisesRegex(ValueError, "arm record must be an object"):
            score(d)

    def test_miss_rate_uses_truth_defect_instance_denominator(self):
        d=example()
        d["pairs"][0]["truth_defects"]=["D1","D2"]
        d["pairs"][0]["old"]=record("FAIL",["D1"],["R1"],100,True)
        d["pairs"][0]["new"]=record("FAIL",["D1"],["R1"],20,True)
        q=self.get(d)["quality"]
        self.assertEqual(q["old"]["missed"],1)
        self.assertEqual(q["old"]["defect_instances"],2)
        self.assertEqual(q["old"]["miss_rate"],0.5)

    def test_false_positive_rate_uses_clean_case_denominator(self):
        d=example()
        d["pairs"][1]["new"]=record("FAIL",[],["R1"],20,True)
        q=self.get(d)["quality"]["new"]
        self.assertEqual(q["clean_rows"],1)
        self.assertEqual(q["false_positive_clean"],1)
        self.assertEqual(q["false_positive_rate"],1.0)

    def test_coverage_uses_required_obligation_denominator(self):
        d=example()
        d["pairs"][1]["required_obligations"]=["R1","R2"]
        d["pairs"][1]["old"]["covered"]=["R1"]
        d["pairs"][1]["new"]["covered"]=["R1"]
        q=self.get(d)["quality"]["new"]
        self.assertEqual(q["required_obligations"],3)
        self.assertEqual(q["covered_obligations"],2)
        self.assertAlmostEqual(q["coverage"],2/3)

    def test_coverage_requires_mandatory_evidence(self):
        d=example()
        d["pairs"][0]["new"]["mandatory_evidence_ok"]=False
        q=self.get(d)["quality"]["new"]
        self.assertEqual(q["claimed_covered_obligations"],2)
        self.assertEqual(q["covered_obligations"],1)
        self.assertEqual(q["coverage"],0.5)

    def test_coverage_requires_browser_pass_when_applicable(self):
        d=example()
        d["pairs"][0]["new"]["browser_ok"]=False
        q=self.get(d)["quality"]["new"]
        self.assertEqual(q["claimed_covered_obligations"],2)
        self.assertEqual(q["covered_obligations"],1)
        self.assertEqual(q["coverage"],0.5)

    def test_zero_metric_denominators_remain_null(self):
        d=example()
        for row in d["pairs"]:
            row.update(phase="init",truth_defects=[],required_obligations=[],browser_required=False)
            for arm in ("old","new"):
                row[arm]=record("READY",[],[],0)
        q=self.get(d)["quality"]["new"]
        self.assertIsNone(q["miss_rate"])
        self.assertIsNone(q["false_positive_rate"])
        self.assertIsNone(q["coverage"])
        self.assertIsNone(q["evidence_compliance"])
        self.assertIsNone(self.get(d)["incremental_token_ratio"])

    def test_zero_old_token_denominator_is_undefined(self):
        d=example()
        for row in d["pairs"]:
            row["old"]["tokens"]=0
            row["new"]["tokens"]=20
        self.assertIsNone(self.get(d)["incremental_token_ratio"])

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
        set_synthetic_pair_id(r)
        r["old"]=record("READY",[],[],5); r["new"]=record("READY",[],[],100); set_synthetic_pair_id(r); d["pairs"].append(r)
        self.assertAlmostEqual(self.get(d)["lifecycle_token_ratio"],140/205)
    def test_resource_aggregation_and_missing_values(self):
        d=example()
        for r in d["pairs"]:
            for a in ("old","new"):
                r[a]["resources"]={"cpu_ms":10,"peak_rss_bytes":100,"asset_bytes":200,"evidence_ref":"synthetic"}
        d["pairs"][1]["new"]["resources"]["peak_rss_bytes"]=300
        d["pairs"][1]["new"]["resources"]["asset_bytes"]=None
        res=self.get(d)["lifecycle_cost"]["new"]["resources"]
        self.assertEqual(res["cpu_ms"]["aggregate"],20)
        self.assertEqual(res["peak_rss_bytes"]["aggregate"],300)
        self.assertIsNone(res["asset_bytes"]["aggregate"])
        self.assertEqual(res["asset_bytes"]["measured_rows"],1)

    def test_invalid_resource_evidence_rejected(self):
        d=example()
        d["pairs"][0]["new"]["resources"]={"cpu_ms":1,"peak_rss_bytes":2,"asset_bytes":3,"evidence_ref":""}
        with self.assertRaises(ValueError): score(d)

    def sequence(self):
        d=example()
        r=copy.deepcopy(d["pairs"][1])
        r.update(case_id="init",phase="init",truth_defects=[],required_obligations=[],browser_required=False)
        set_synthetic_pair_id(r)
        r["old"]=record("READY",[],[],5)
        r["new"]=record("READY",[],[],100)
        d["pairs"].insert(0,r)
        for i,row in enumerate(d["pairs"],1):
            row.update(sequence="pilot",step=i)
        return d

    def test_lifecycle_break_even_in_observed_sequence(self):
        d=self.sequence()
        seq=self.get(d)["lifecycle_sequences"][0]
        self.assertTrue(seq["measurement_complete_for_observed_prefix"])
        self.assertEqual(seq["observed_sustained_break_even_step"],3)
        self.assertEqual(seq["observed_token_savings"],65)

    def test_missing_lifecycle_step_or_tokens_not_guessed(self):
        d=self.sequence()
        d["pairs"][1]["step"]=4
        self.assertIsNone(self.get(d)["lifecycle_sequences"][0]["observed_token_savings"])
        d=self.sequence()
        d["pairs"][1]["new"]["tokens"]=None
        self.assertIsNone(self.get(d)["lifecycle_sequences"][0]["observed_sustained_break_even_step"])

    def test_duplicate_lifecycle_step_rejected(self):
        d=self.sequence()
        d["pairs"][1]["step"]=1
        with self.assertRaises(ValueError): score(d)

    def test_clean_false_positive(self):
        d=example(); d["pairs"][1]["new"]=record("FAIL",[],["R1"],20,True)
        self.assertEqual(self.get(d)["quality"]["new"]["false_positive_clean"],1)
    def test_known_product_defect_wrong_pass(self):
        d=example(); d["pairs"][0]["new"]["status"]="PASS"
        self.assertEqual(self.get(d)["quality"]["new"]["false_pass"],1)
    def test_not_run_coverage_rejected(self):
        d=example(); d["pairs"][0]["new"]["status"]="NOT_RUN"
        with self.assertRaises(ValueError): score(d)



    def clustered(self):
        d = example()
        first = d["pairs"][0]
        first.update(cluster_id="project-A")
        first["new"] = record("FAIL", [], ["R1"], 20, True)
        second = copy.deepcopy(first)
        second.update(case_id="defect-b", cluster_id="project-B")
        set_synthetic_pair_id(second)
        second["new"] = record("FAIL", ["D1"], ["R1"], 20, True)
        d["pairs"].append(second)
        d["pairs"][1]["cluster_id"] = "project-A"
        return d

    def uncertainty(self, d):
        return score(d)["strata"][0]["paired_cluster_uncertainty"]

    def test_cluster_intervals_reproducible_and_not_release(self):
        d = self.clustered()
        r = self.uncertainty(d)
        self.assertEqual(r, self.uncertainty(d))
        self.assertEqual(r["status"], "EXPLORATORY_ONLY")
        self.assertEqual(r["cluster_count"], 2)
        self.assertEqual(r["old_miss_rate_95"], [1.0, 1.0])
        self.assertEqual(r["new_miss_rate_95"], [0.0, 1.0])
        self.assertEqual(r["miss_rate_difference_95"], [-1.0, 0.0])
        self.assertFalse(score(d)["release_authorized"])

    def test_replicates_share_cluster(self):
        d = self.clustered()
        row = copy.deepcopy(d["pairs"][0])
        row["replicate"] = 2
        set_synthetic_pair_id(row)
        row["cluster_id"] = "wrong-project"
        d["pairs"].append(row)
        with self.assertRaises(ValueError):
            score(d)
        row["cluster_id"] = "project-A"
        self.assertEqual(self.uncertainty(d)["cluster_count"], 2)

    def test_no_cluster_or_single_cluster_unavailable(self):
        self.assertEqual(self.uncertainty(example())["status"], "UNAVAILABLE")
        d = self.clustered()
        d["pairs"][-1]["cluster_id"] = "project-A"
        r = self.uncertainty(d)
        self.assertEqual(r["cluster_count"], 1)
        self.assertIsNone(r["miss_rate_ratio_95"])

    def test_zero_misses_not_fake_zero_width_interval(self):
        d = self.clustered()
        d["pairs"][0]["new"]["detected"] = ["D1"]
        r = self.uncertainty(d)
        self.assertEqual(r["status"], "UNAVAILABLE")
        self.assertIsNone(r["new_miss_rate_95"])

    def test_zero_baseline_resamples_not_discarded(self):
        d = self.clustered()
        d["pairs"][-1]["old"] = record("FAIL", ["D1"], ["R1"], 100, True)
        r = self.uncertainty(d)
        self.assertEqual(r["status"], "EXPLORATORY_ONLY")
        self.assertLess(r["valid_ratio_draws"], r["draws"])
        self.assertIsNone(r["miss_rate_ratio_95"])

    def test_bootstrap_rejects_too_few_draws(self):
        d = self.clustered()
        rows = validate(d)
        with self.assertRaisesRegex(ValueError, "draws must be an integer"):
            paired_cluster_bootstrap(rows, draws=0)
        with self.assertRaisesRegex(ValueError, "draws must be an integer"):
            paired_cluster_bootstrap(rows, draws=99)

    def test_bootstrap_rejects_non_integer_seed(self):
        d = self.clustered()
        rows = validate(d)
        with self.assertRaisesRegex(ValueError, "seed must be an integer"):
            paired_cluster_bootstrap(rows, seed="20261215")


if __name__ == "__main__": unittest.main()
