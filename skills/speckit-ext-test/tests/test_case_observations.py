"""Self-contained tests for the report projection, with real hashed JUnit files."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import report


class ReportTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.run_dir = Path(tmp.name)
        self.plan = dict(target="app", baseline="v1", environment="test")
        self.jobs = {}
        self.matrix = dict(cases=[], coverage=[], sources=[])
        self.gate = dict(status="FAIL", job_statuses={}, input_hashes={}, plan_sha256="plan",
                         snapshot={}, counts={"scenarios":{"passed":0,"total":1}},
                         test_design={}, browser_cases=[], metrics={}, failures=["failed"], blocked=[])

    def job(self, key, xml, status="FAIL"):
        path = self.run_dir / (key + ".xml")
        path.write_text('<testsuite failures="1">' + xml + '</testsuite>', encoding="utf-8")
        self.jobs[key] = dict(junit=path.name, artifacts=[])
        record = self.run_dir / (key + ".result.json")
        report.verify.write(record, dict(job=key, plan_sha256="plan", snapshot={}, source_unchanged=True,
                                         artifacts={path.name:report.verify.digest(path)}, started=0,
                                         finished=1, exit_code=1))
        self.gate["input_hashes"][record.name] = report.verify.digest(record)
        self.gate["job_statuses"][key] = status

    def case(self, key, job, name, outcome=False):
        case = dict(id=key, job=job, case="::"+name, title=key, steps="run", expected="ok", assertion="eq")
        if outcome:
            artifact = key + ".json"
            self.jobs[job]["artifacts"].append(artifact)
            case["outcome"] = dict(artifact=artifact, same=[["a","b"]], equals={"a":"SECRET_VALUE"})
        self.matrix["cases"].append(case)

    def project(self):
        return report.case_observations(self.run_dir,self.plan,self.jobs,self.gate,self.matrix)

    def test_failed_job_keeps_passing_case_and_original_gate(self):
        self.job("one", '<testcase name="ok"/><testcase name="extra"><failure>SECRET_LOG</failure></testcase>')
        self.job("two", '<testcase name="ok"><failure/></testcase><testcase name="skip"><skipped/></testcase>')
        self.case("A","one","ok")
        self.case("B","two","ok")
        self.case("C","two","skip")
        self.case("D","two","absent")
        self.matrix["coverage"] = [dict(id="SC1", group="scenarios", case_ids=["A"], source_ids=[])]
        obs = self.project()
        summary = report.compact(self.plan,self.gate,self.run_dir,obs)
        self.assertEqual(summary["status"], "FAIL")
        self.assertEqual(summary["counts"], {"scenarios":{"passed":0,"total":1}})
        self.assertEqual(summary["case_observations"]["native"], dict(passed=1,failed=1,skipped=1,unknown=1))
        self.assertEqual(obs["totals"]["business_checks"]["unconfigured"], 4)
        doc = report.render(self.run_dir,self.plan,self.jobs,self.gate,self.matrix,obs)
        self.assertIn("0/1 通过", doc)
        self.assertRegex(doc, r"SC1 .*1/1 通过.*FAIL .*NOT_PASSED")
        self.assertNotIn("SECRET_LOG", doc + json.dumps(summary))

    def test_browser_and_business_use_separate_bindings(self):
        self.job("one", ''.join(f'<testcase name="{i}"/>' for i in range(5)))
        for i in range(5):
            self.case(f"C{i}","one",str(i),outcome=i<4)
        self.gate["browser_cases"] = [dict(id="C0", job="one", case="::1", status="BLOCKED")]
        self.gate["business_checks"] = [
            dict(case_id="C2",artifact="C2.json",status="BLOCKED",reason="missing observation"),
            dict(case_id="C1",artifact="C1.json",status="FAIL",reason="business value mismatch"),
            dict(case_id="C0",artifact="C0.json",status="PASS")]
        obs = self.project()
        self.assertEqual(obs["totals"]["business_checks"], dict(matched=1,mismatched=1,unverified=2,unconfigured=1))
        self.assertEqual(obs["rows"]["C0"]["observed"], "PASS")
        self.assertEqual(obs["rows"]["C1"]["observed"], "BLOCKED")
        self.assertEqual(obs["rows"]["C3"]["business"], "UNVERIFIED")
        self.assertNotIn("SECRET_VALUE", json.dumps(report.compact(self.plan,self.gate,self.run_dir,obs)))

    def test_changed_junit_cannot_supply_passing_evidence(self):
        self.job("one", '<testcase name="ok"/>')
        self.case("A","one","ok")
        (self.run_dir/"one.xml").write_text('<testsuite><testcase name="ok"/></testsuite>', encoding="utf-8")
        self.assertEqual(self.project()["rows"]["A"]["native"], "UNKNOWN")


if __name__ == "__main__":
    unittest.main()
