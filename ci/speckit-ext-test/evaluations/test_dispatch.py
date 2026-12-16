"""Fault-injection and clean controls for the public dispatch service, not blind Agent trials."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

import dispatch_fixture as fixture

SKILL = Path(__file__).resolve().parents[3]/"skills"/"speckit-ext-test"
sys.path.insert(0, str(SKILL/"scripts"))
import business_checks
import reconcile


class Dispatch(unittest.TestCase):
    def test_business_oracle(self):
        case = {"id":"dispatch", "job":"api", "case":"Dispatch::book", "outcome":fixture.RULE}
        business_checks.bindings({"cases":[case]}, {"api":{"junit":"api.xml","artifacts":["dispatch.json"]}})
        for variant in [*fixture.CLEAN, *fixture.FAULTS]:
            with self.subTest(variant=variant), tempfile.TemporaryDirectory() as tmp:
                run = Path(tmp).resolve()
                path = run/"dispatch.json"
                values = fixture.exercise(variant)
                path.write_text(json.dumps({"case":case["case"], "values":values}), encoding="utf-8")
                result = business_checks.evaluate(run, case, {case["case"]:"PASS"},
                                                  {path.name:reconcile.digest(path)})
                if variant in fixture.CLEAN:
                    self.assertEqual(result["status"], "PASS", result)
                else:
                    self.assertEqual(result["status"], "FAIL", result)
                    self.assertIn(fixture.FAULTS[variant], sum(result["fields"], []))
