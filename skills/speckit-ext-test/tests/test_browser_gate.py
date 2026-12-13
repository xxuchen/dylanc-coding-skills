"""Synthetic structural checks only. Actual browser proof is exercised in CI."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import browser_gate as gate


class BrowserGateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.url = "http://localhost:8000/"
        self.api = self.url + "api/orders"
        self.rows = []
        self.jobs = {"ui": {"junit": "ui.xml", "artifacts": []}}
        for cat in ("current", "related", "smoke", "exploratory"):
            row = {"id": cat, "category": cat, "title": cat, "steps": "Click",
                   "expected": "Business result", "job": "ui", "case": "Case::" + cat,
                   "trace": cat + ".zip", "screenshot": cat + ".png",
                   "page_url": self.url, "api_requests": [{"method": "POST", "url": self.api, "status": 201}]}
            self.rows.append(row)
            self.jobs["ui"]["artifacts"].extend([row["trace"], row["screenshot"]])
        self.rows[0]["scenarios"] = ["SC"]
        self.rows[1]["regressions"] = ["REG"]
        self.plan = {"scenarios": {"SC": [{"job": "ui", "case": "Case::current"}]},
                     "regressions": {"REG": [{"job": "ui", "case": "Case::related"}]},
                     "browser": {"required": True, "base_url": self.url, "cases": self.rows}}

    def test_valid_plan(self):
        self.assertEqual(len(gate.validate(self.plan, self.jobs, True, self.url)), 4)

    def test_frontend_mismatch(self):
        with self.assertRaisesRegex(ValueError, "frontend_url"):
            gate.validate(self.plan, self.jobs, True, "http://localhost:9000/")

    def test_related_missing(self):
        self.rows.pop(1)
        with self.assertRaisesRegex(ValueError, "unclassified browser scope"):
            gate.validate(self.plan, self.jobs, True)

    def test_smoke_missing(self):
        self.rows.pop(2)
        with self.assertRaisesRegex(ValueError, "mandatory"):
            gate.validate(self.plan, self.jobs, True)

    def test_trace_reused(self):
        self.rows[1]["trace"] = self.rows[0]["trace"]
        with self.assertRaisesRegex(ValueError, "unique captured"):
            gate.validate(self.plan, self.jobs, True)

    def synthetic_trace(self, methods=("goto", "click", "expect"), status=201, page=None):
        page = page or self.url
        records = [{"type": "context-options", "browserName": "chromium"}]
        for i, method in enumerate(methods):
            records += [{"type": "before", "callId": str(i), "method": method, "params": {"url": page}},
                        {"type": "after", "callId": str(i)}]
        network = [{"type": "resource-snapshot", "snapshot": {"request": {"method": method, "url": url},
                    "response": {"status": code}}} for method, url, code in
                   (("GET", page, 200), ("POST", self.api, status))]
        path = self.root / "fixture.zip"
        with zipfile.ZipFile(path, "w") as z:
            for name, values in (("trace.trace", records), ("trace.network", network)):
                z.writestr(name, "\n".join(json.dumps(x) for x in values))
        return path

    def test_structural_trace(self):
        self.assertTrue(gate.inspect_trace(self.synthetic_trace(), self.rows[0]))

    def test_page_load_only(self):
        with self.assertRaisesRegex(ValueError, "interaction missing"):
            gate.inspect_trace(self.synthetic_trace(("goto", "expect")), self.rows[0])

    def test_assertion_missing(self):
        with self.assertRaisesRegex(ValueError, "assertion missing"):
            gate.inspect_trace(self.synthetic_trace(("goto", "click")), self.rows[0])

    def test_api_mismatch(self):
        with self.assertRaisesRegex(ValueError, "API response missing"):
            gate.inspect_trace(self.synthetic_trace(status=200), self.rows[0])

    def test_wrong_page(self):
        with self.assertRaisesRegex(ValueError, "navigation"):
            gate.inspect_trace(self.synthetic_trace(page=self.url + "wrong"), self.rows[0])

    def test_empty_zip(self):
        path = self.root / "empty.zip"
        with zipfile.ZipFile(path, "w"):
            pass
        with self.assertRaisesRegex(ValueError, "missing Playwright"):
            gate.inspect_trace(path, self.rows[0])


if __name__ == "__main__":
    unittest.main()
