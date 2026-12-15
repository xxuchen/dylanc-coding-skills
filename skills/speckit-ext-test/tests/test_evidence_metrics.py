"""Unit tests for deterministic evidence_metrics helper (JaCoCo, LCOV, PIT, JUnit merge)."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import evidence_metrics as em


class EvidenceMetricsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.git("init", "-q")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        src = self.root / "src/main/java/com/demo/Calc.java"
        src.parent.mkdir(parents=True, exist_ok=True)
        src.write_text("class Calc {\n  int a() { return 1; }\n}\n", encoding="utf-8")
        ts = self.root / "web/rules.ts"
        ts.parent.mkdir(parents=True, exist_ok=True)
        ts.write_text("export const a = 1;\n", encoding="utf-8")
        self.git("add", ".")
        self.git("commit", "-qm", "base")
        self.base_sha = subprocess.check_output(
            ["git", "-C", str(self.root), "rev-parse", "HEAD"], text=True
        ).strip()
        # Modify lines 2-4 in Calc.java and line 2 in web/rules.ts
        src.write_text(
            "class Calc {\n  int a(boolean x) {\n    if (x) return 1;\n    return 2;\n  }\n}\n",
            encoding="utf-8",
        )
        ts.write_text("export const a = 1;\nexport const b = (x: boolean) => x ? 1 : 2;\n", encoding="utf-8")
        self.git("add", ".")
        self.git("commit", "-qm", "change")

    def git(self, *args):
        subprocess.run(["git", "-C", str(self.root), *args], check=True, capture_output=True)

    def test_jacoco_and_pit_changed_coverage_cli(self):
        jacoco = self.root / "jacoco-raw.xml"
        jacoco.write_text(
            '<?xml version="1.0"?>'
            '<report name="demo"><package name="com/demo"><sourcefile name="Calc.java">'
            '<line nr="2" mi="0" ci="2" mb="0" cb="0"/>'
            '<line nr="3" mi="0" ci="3" mb="1" cb="1"/>'
            '<line nr="4" mi="2" ci="0" mb="0" cb="0"/>'
            '<line nr="10" mi="5" ci="0" mb="0" cb="0"/>'
            '</sourcefile></package></report>',
            encoding="utf-8",
        )
        pit = self.root / "pit-mutations.xml"
        pit.write_text(
            '<?xml version="1.0"?><mutations>'
            '<mutation status="KILLED"/>'
            '<mutation status="TIMED_OUT"/>'
            '<mutation status="SURVIVED"/>'
            '<mutation status="NO_COVERAGE"/>'
            '</mutations>',
            encoding="utf-8",
        )
        metrics_out = self.root / "metrics.json"
        proc = subprocess.run(
            [
                sys.executable, str(SCRIPTS / "evidence_metrics.py"), "changed-coverage",
                "--root", str(self.root), "--base", self.base_sha,
                "--jacoco", str(jacoco), "--pit", str(pit),
                "--write-metrics", str(metrics_out),
            ],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        summary = json.loads(proc.stdout)
        self.assertEqual(summary["metrics"]["changed_line"]["numerator"], 2)
        self.assertEqual(summary["metrics"]["changed_line"]["denominator"], 3)
        self.assertEqual(summary["metrics"]["changed_branch"]["numerator"], 1)
        self.assertEqual(summary["metrics"]["changed_branch"]["denominator"], 2)
        self.assertEqual(summary["metrics"]["core_mutation"]["numerator"], 2)
        self.assertEqual(summary["metrics"]["core_mutation"]["denominator"], 4)
        self.assertEqual(summary["missed_line_samples"], ["src/main/java/com/demo/Calc.java:4"])

        written = json.loads(metrics_out.read_text(encoding="utf-8"))
        self.assertEqual(written["changed_line"], {"numerator": 2, "denominator": 3, "evidence": "jacoco-raw.xml"})
        self.assertEqual(written["core_mutation"], {"numerator": 2, "denominator": 4, "evidence": "pit-mutations.xml"})

    def test_lcov_changed_coverage(self):
        lcov = self.root / "lcov.info"
        lcov.write_text(
            "SF:web/rules.ts\n"
            "DA:1,1\n"
            "DA:2,1\n"
            "BRDA:2,0,0,1\n"
            "BRDA:2,0,1,0\n"
            "end_of_record\n",
            encoding="utf-8",
        )
        changed = em._changed_lines_by_file(self.root, self.base_sha)
        res = em.lcov_changed_coverage(lcov, changed)
        self.assertEqual(res["changed_line"], {"numerator": 1, "denominator": 1})
        self.assertEqual(res["changed_branch"], {"numerator": 1, "denominator": 2})

    def test_merge_junit_and_jest_json(self):
        x1 = self.root / "TEST-A.xml"
        x2 = self.root / "TEST-B.xml"
        x1.write_text('<testsuite name="A" tests="1" failures="0"><testcase classname="A" name="t1"/></testsuite>', encoding="utf-8")
        x2.write_text('<testsuite name="B" tests="1" failures="0"><testcase classname="B" name="t2"/></testsuite>', encoding="utf-8")
        merged = self.root / "merged.xml"
        res = em.merge_junit_xml([str(x1), str(x2)], str(merged))
        self.assertEqual(res["suites"], 2)
        root = ET.parse(merged).getroot()
        self.assertEqual(root.tag, "testsuites")
        self.assertEqual(len(root.findall("testsuite")), 2)

        jest_json = self.root / "jest.json"
        jest_json.write_text(json.dumps({
            "testResults": [{
                "name": "/tmp/rules.spec.ts",
                "assertionResults": [
                    {"fullName": "rules pass", "status": "passed", "duration": 12},
                    {"fullName": "rules fail", "status": "failed", "duration": 5, "failureMessages": ["boom"]},
                    {"fullName": "rules skip", "status": "pending", "duration": 0},
                ],
            }]
        }), encoding="utf-8")
        jest_xml = self.root / "jest.xml"
        jres = em.jest_json_to_junit(str(jest_json), str(jest_xml))
        self.assertEqual(jres["cases"], 3)
        jroot = ET.parse(jest_xml).getroot()
        ts = jroot.find("testsuite")
        self.assertEqual(ts.attrib["tests"], "3")
        self.assertEqual(ts.attrib["failures"], "1")
        self.assertEqual(ts.attrib["skipped"], "1")

    def test_invalid_base_ref_fails_cleanly(self):
        jacoco = self.root / "j.xml"
        jacoco.write_text("<report/>", encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, str(SCRIPTS / "evidence_metrics.py"), "changed-coverage",
             "--root", str(self.root), "--base", "nonexistent-ref-xyz", "--jacoco", str(jacoco)],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(proc.returncode, 2)
        err = json.loads(proc.stderr)
        self.assertEqual(err["status"], "ERROR")
        self.assertIn("git diff failed", err.get("detail", ""))


if __name__ == "__main__":
    unittest.main()
