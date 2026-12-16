"""Report projection must agree with native and browser evidence."""
import tempfile
import unittest
from pathlib import Path
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import report
import test_verify


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.run = Path(self.temp.name).resolve()
        self.plan = {"target": "quote", "baseline": "HEAD", "environment": "development"}
        self.jobs = {"ui": {"junit": "ui.xml"}}
        self.matrix = {
            "sources": [{"id": "S1", "path": "specs/quote/spec.md", "locator": "FR-001"}],
            "cases": [{"id": "C1", "job": "ui", "case": "Demo::works",
                       "title": "Quote", "steps": "Open quote", "expected": "Price displayed",
                       "assertion": "Price equals approved amount"}],
            "coverage": [{"group": "requirements", "id": "FR-001",
                          "source_ids": ["S1"], "case_ids": ["C1"]}],
        }
        self.gate = {
            "status": "BLOCKED", "snapshot": "fixture", "browser_cases": [{
                "id": "browser-quote", "category": "current", "title": "Quote",
                "steps": "Open quote", "expected": "Price displayed",
                "actual": "Browser evidence did not pass", "status": "BLOCKED",
                "trace": "quote.zip", "screenshot": "quote.png",
                "job": "ui", "case": "Demo::works"}],
            "job_statuses": {"ui": "PASS"}, "counts": {}, "metrics": {},
            "test_design": {}, "failures": [], "blocked": ["browser browser-quote"],
            "input_hashes": {},
        }

    def test_reject_summary_that_overrules_business_failure(self):
        self.gate["business_checks"] = [dict(case_id="TC1",artifact="trip.json",status="FAIL",
            reason="business value mismatch",fields=[["expected","observed"]])] * 12
        for status in ("PASS", "BLOCKED"):
            self.gate["status"] = status
            with self.assertRaises(ValueError):
                report.decision(self.gate)
        self.gate["status"] = "FAIL"
        issues = report.decision(self.gate)["business_issues"]
        self.assertEqual(issues["total"],12)
        self.assertEqual(issues["omitted"],4)
        self.assertEqual(issues["items"][0]["labels"],[["expected","observed"]])

    def render(self):
        with patch.object(report, "case_results", return_value={"ui": {"Demo::works": "PASS"}}):
            return report.render(self.run, self.plan, self.jobs, self.gate, self.matrix)

    def test_browser_failure_cannot_be_reported_as_covered_pass(self):
        document = self.render()
        self.assertIn("NOT_PASSED", document)

    def test_native_and_browser_pass_report_covered(self):
        self.gate["status"] = "PASS"
        self.gate["browser_cases"][0]["status"] = "PASS"
        self.gate["browser_cases"][0]["actual"] = "Browser evidence passed"
        self.gate["blocked"] = []
        document = self.render()
        self.assertNotIn("NOT_PASSED", document)

    def test_report_rejects_gate_projection_drift(self):
        fixture = test_verify.GateTests("test_pass")
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        # Git returns a canonical absolute root on Windows; use the same
        # resolved path for the repository-root identity check.
        fixture.root = fixture.root.resolve()
        fixture.run_dir = fixture.root / ".specify/verification/runs/test"
        fixture.freeze()
        fixture.run_job()
        fixture.gate("PASS", 0)
        original_gate = report.verify.gate

        def altered(*args, **kwargs):
            value = original_gate(*args, **kwargs)
            value["job_statuses"]["api"] = "FAIL"
            return value

        with patch.object(report.verify, "gate", side_effect=altered):
            with self.assertRaisesRegex(ValueError, "recorded gate or evidence differs"):
                report.verified_gate(fixture.root, fixture.run_dir)

    def test_safe_detail_redacts_urls_paths_tokens_and_json_errors(self):
        import json
        self.assertEqual(report._safe_detail(ValueError("invalid case origin: TC-B1")), "invalid case origin: TC-B1")
        self.assertEqual(report._safe_detail(json.JSONDecodeError("bad", "secret_json", 0)), "invalid JSON")
        self.assertEqual(report._safe_detail(OSError("C:\\secret\\path")), "")
        redacted = report._safe_detail(ValueError("failed https://internal.example/api C:\\secret\\file.json TokenValue1234567890abcdef123456"))
        self.assertNotIn("internal.example", redacted)
        self.assertNotIn("C:\\secret", redacted)
        self.assertNotIn("TokenValue1234567890abcdef123456", redacted)


if __name__ == "__main__":
    unittest.main()
