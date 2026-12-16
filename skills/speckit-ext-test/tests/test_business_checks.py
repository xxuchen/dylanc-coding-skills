"""Native JUnit passes in these cases. Only the independent field checks vary."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

import test_verify
from design_fixture import prepare_design

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import business_checks
import reconcile


class BusinessChecks(unittest.TestCase):
    def setUp(self):
        self.h = test_verify.GateTests()
        self.h.setUp()
        self.addCleanup(self.h.doCleanups)
        # Match the CLI, including when Windows TEMP is a short path alias.
        self.evidence_dir = self.h.run_dir.resolve()
        self.rule = {"artifact": "edit.json",
                     "distinct": [["new.po", "old.po", "old.pro"]],
                     "same": [["new.po", "saved.po", "view.po"], ["old.pro", "saved.pro"]],
                     "equals": {"status": 200, "writes": 1}}
        self.values = {"new.po": "sensitive-NEW", "old.po": "OLD", "old.pro": "C",
                       "saved.po": "sensitive-NEW", "view.po": "sensitive-NEW", "saved.pro": "C",
                       "status": 200, "writes": 1}
        self.case = {"id": "TC-1", "job": "api", "case": "Demo::works", "outcome": self.rule}
        self.h.job["artifacts"].append("edit.json")

    def run_case(self, changes=None, expect_freeze=True):
        self.values.update(changes or {})
        raw = json.dumps({"case": self.case["case"], "values": self.values})
        self.h.job["argv"][-1] += "; Path(" + repr(str(self.evidence_dir / "edit.json")) + ").write_text(" + repr(raw) + ")"
        self.h.put("plan.json", self.h.plan)
        m = prepare_design(self.h.root, self.evidence_dir, self.h.plan, "spec.md")
        m["cases"][0]["outcome"] = self.rule
        self.h.put("test-matrix.json", m)
        proc = self.h.call("freeze")
        if not expect_freeze:
            self.assertNotEqual(proc.returncode, 0)
            return
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.h.run_job()

    def finish(self, status):
        p = subprocess.run([sys.executable, str(test_verify.SCRIPT.with_name("report.py")), "finish",
                            "--root", str(self.h.root), "--run-id", "test"], capture_output=True, text=True)
        self.assertEqual(p.returncode, {"PASS": 0, "FAIL": 1, "BLOCKED": 2}[status], p.stderr + p.stdout)
        self.assertEqual(json.loads(p.stdout)["status"], status)
        report = (self.evidence_dir / "report.generated.md").read_text(encoding="utf-8")
        gate = (self.evidence_dir / "gate.json").read_text(encoding="utf-8")
        self.assertNotIn("sensitive-NEW", p.stdout + report + gate)
        self.assertEqual(json.loads(gate)["job_statuses"]["api"], status)
        return report

    def test_correct_order(self):
        self.run_case()
        self.assertIn("业务数据核对", self.finish("PASS"))

    def test_http_200_and_green_junit_but_carrier_number_corrupted(self):
        self.run_case({"saved.pro": self.values["new.po"]})
        report = self.finish("FAIL")
        self.assertIn("saved.pro", report)
        self.assertIn("business value mismatch", report)

    def test_tampered_observation(self):
        self.run_case()
        self.h.put("edit.json", {})
        self.assertIn("artifact changed", self.finish("BLOCKED"))

    def test_unbound_artifact_rejected_before_execution(self):
        self.rule["artifact"] = "other.json"
        self.run_case(expect_freeze=False)

    def test_status_only_and_self_comparison_rejected(self):
        for groups in ([], [["old.pro", "old.pro"]]):
            self.rule["same"] = groups
            with self.assertRaises(ValueError):
                business_checks.bindings({"cases": [self.case]}, {"api": self.h.job})

    def observe(self, raw, native="PASS"):
        file = self.evidence_dir / "edit.json"
        file.write_text(raw, encoding="utf-8")
        return business_checks.evaluate(self.evidence_dir, self.case, {"Demo::works": native},
                                        {file.name: reconcile.digest(file)})["status"]

    def test_controls(self):
        for updates, expected in [({}, "PASS"), ({"saved.po": "OLD"}, "FAIL"),
                                  ({"view.po": "OLD"}, "FAIL"), ({"writes": True}, "FAIL"),
                                  ({"old.pro": "OLD"}, "BLOCKED"), ({"status": 500}, "FAIL")]:
            with self.subTest(updates=updates):
                raw = json.dumps({"case": "Demo::works", "values": dict(self.values, **updates)})
                self.assertEqual(self.observe(raw), expected)
        del self.values["saved.po"]
        self.assertEqual(self.observe(json.dumps({"case": "Demo::works", "values": self.values})), "BLOCKED")
        self.values["saved.pro"] = "wrong"
        self.assertEqual(self.observe(json.dumps({"case": "Demo::works", "values": self.values})), "FAIL")

    def test_denial_cannot_write(self):
        self.rule = {"artifact": "edit.json", "same": [["before", "after"]], "equals": {"status": 403}}
        self.case["outcome"] = self.rule
        for status, after, expected in [(403, "a", "PASS"), (200, "a", "FAIL"), (403, "b", "FAIL")]:
            self.assertEqual(self.observe(json.dumps({"case": "Demo::works", "values": {
                "before": "a", "after": after, "status": status}})), expected)

    def test_reject_ambiguous_and_wrong_case_evidence(self):
        good = json.dumps({"case": "Demo::works", "values": self.values})
        self.assertEqual(self.observe(good, "SKIPPED"), "BLOCKED")
        for raw in (good.replace("Demo::works", "Other"), '{"case":"Other",' + good[1:],
                    good.replace("200", "NaN"), "", "{}", "[]"):
            self.assertEqual(self.observe(raw), "BLOCKED")

    def test_order_duplicates_and_exact_totals(self):
        self.rule.update(ordered=[["route", "persisted"]], counts={"route": 3, "charges": 3, "drops": 0},
                         sum_half_up=[dict(parts="charges", total="total", places=2)])
        business_checks.bindings({"cases": [self.case]}, {"api": self.h.job})
        self.values.update(route=["A","B","A"], persisted=["A","B","A"], charges=["0.005","0.005","-0.015"],
                           total="-0.01", drops=[])
        for changes, status in [({}, "PASS"), ({"persisted":["A","A","B"]}, "FAIL"),
                                ({"persisted":["A","B"]}, "FAIL"), ({"total":"0.00"}, "FAIL"),
                                ({"charges":[0.005,"0.005","-0.015"]}, "BLOCKED"),
                                ({"drops":["duplicate"]}, "FAIL"), ({"total":"NaN"}, "BLOCKED"),
                                ({"route":[True,2,3],"persisted":[1,2,3]}, "FAIL"),
                                ({"persisted":[[1]]}, "BLOCKED"), ({"total":1}, "BLOCKED"),
                                ({"total":"bad", "saved.pro":"wrong"}, "FAIL")]:
            with self.subTest(changes=changes):
                self.assertEqual(self.observe(json.dumps({"case": "Demo::works",
                    "values":dict(self.values, **changes)})), status)

    def test_ambiguous_rules(self):
        for change in (dict(ordered=[["a","b"]]), dict(counts={"a":True}),
                       dict(counts={"old.po":1}), dict(ordered=[["a","a"]],counts={"a":2}),
                       dict(sum_half_up=[dict(parts="a",total="total",places=True)],counts={"a":2})):
            with self.subTest(change=change), self.assertRaises(ValueError):
                case = dict(self.case, outcome=dict(self.rule, **change))
                business_checks.bindings({"cases":[case]}, {"api":self.h.job})


class FeeVectors(unittest.TestCase):
    def test_signed_boundaries_and_net_zero(self):
        cases = business_checks.fee_vectors("0.125")
        rows = {tuple(row["inputs"]):row for row in cases}
        self.assertEqual(rows[("0.12",)]["expected"],"0.02")
        self.assertEqual(rows[("-0.04",)]["expected"],"-0.01")
        self.assertEqual(rows[("0.04","-0.04")]["expected"],"0.00")
        self.assertTrue(rows[("0.01","-0.04")]["differs_per_line"])
        self.assertTrue(rows[("-0.01","-0.03")]["differs_per_line"])

    def test_exact_currency_scale(self):
        from decimal import Decimal, ROUND_HALF_UP
        for rate in ("0.125","0.20","0.000001","0.999999","1"):
            for places in (0,2,3,6):
                rows = business_checks.fee_vectors(rate, places)
                self.assertLessEqual(len(rows),15)
                for row in rows:
                    total = sum(Decimal(s) for s in row["inputs"]) * Decimal(rate)
                    expected = total.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
                    self.assertEqual(Decimal(row["expected"]), expected)

    def test_out_of_scope_rate(self):
        for rate in ("0","0.000000","9","-0.10","0.0000001","12.5%","1e-3",0.125,False):
            with self.subTest(rate=rate), self.assertRaises(ValueError):
                business_checks.fee_vectors(rate)

    def test_calendar_vectors(self):
        rows = business_checks.calendar_vectors("2026-04-01")
        self.assertIn("2024-02-29",rows["before"])
        self.assertIn("2027-01-01",rows["from"])
        self.assertEqual(rows["from"][0],"2026-04-01")
        self.assertEqual(rows["before"][-1],"2026-03-31")
        rows = business_checks.calendar_vectors("2100-01-01")
        self.assertIn("2096-02-29",rows["before"])
        self.assertIn("2104-02-29",rows["from"])
        with self.assertRaises(ValueError):
            business_checks.calendar_vectors("2100-02-29")

    def test_compose_boundary_inputs_in_one_call(self):
        p = subprocess.run([sys.executable,business_checks.__file__,"--fee-rate","0.125",
                            "--cutover","2026-04-01","--boundaries"],capture_output=True,text=True)
        self.assertEqual(p.returncode,0,p.stderr)
        bundle = json.loads(p.stdout)
        self.assertIn("2027-01-01",bundle["calendar"]["from"])
        self.assertTrue(bundle["fees"])
        self.assertEqual(bundle["boundaries"],business_checks.boundaries())
        self.assertEqual(len(bundle["boundaries"]["keys"]),4)
        self.assertIn(1000,bundle["boundaries"]["magnitudes"])
