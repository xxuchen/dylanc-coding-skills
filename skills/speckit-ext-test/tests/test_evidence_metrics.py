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
import verify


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

    def test_untracked_lcov_respects_paths_ignores_and_index(self):
        path = "web/报价 模块/tax.ts"
        new = self.root / path
        new.parent.mkdir()
        new.write_bytes(b"// new\r\nexport const fee = (x) => x ? 2 : 3;")
        (self.root / ".gitignore").write_text("web/generated.ts\n")
        (self.root / "web/generated.ts").write_text("ignored\n")
        (self.root / "other.ts").write_text("out of scope\n")
        lcov = self.root / "lcov.info"
        lcov.write_text(
            "SF:web/rules.ts\nDA:2,1\nBRDA:2,0,0,1\nBRDA:2,0,1,1\nend_of_record\n"
            f"SF:{new.as_posix()}\nDA:2,0\nBRDA:2,0,0,-\nBRDA:2,0,1,0\nend_of_record\n"
            "SF:web/generated.ts\nDA:1,0\nend_of_record\nSF:other.ts\nDA:1,0\nend_of_record\n",
            encoding="utf-8",
        )
        index = self.root / ".git/index"
        before = index.read_bytes()
        for staged in (False, True):
            if staged:
                self.git("add", "--", path)
            changed = em._changed_lines_by_file(self.root, self.base_sha, ["web"])
            if not staged:
                self.assertEqual(index.read_bytes(), before)
            result = em.lcov_changed_coverage(lcov, changed)
            self.assertEqual(result["matched_files"], sorted(["web/rules.ts", path]))
            self.assertEqual(result["changed_line"], {"numerator": 1, "denominator": 2})
            self.assertEqual(result["changed_branch"], {"numerator": 2, "denominator": 4})
            self.assertEqual(result["missed_line_samples"], [path + ":2"])

    def test_new_source_missing_from_report_cannot_shrink_denominator(self):
        path = "src/main/java/com/demo/New.java"
        (self.root / path).write_text("class New { int calc() { return 42; } }\n")
        xml = self.root / "jacoco.xml"
        xml.write_text('<report><package name="com/demo"><sourcefile name="Calc.java">'
                       '<line nr="3" ci="2" cb="2"/></sourcefile></package></report>')
        out = self.root / "metrics.json"
        for staged in (False, True):
            if staged:
                self.git("add", "--", path)
            proc = subprocess.run(
                [sys.executable, em.__file__, "changed-coverage", "--root", str(self.root),
                 "--base", self.base_sha, "--jacoco", str(xml), "--write-metrics", str(out)],
                capture_output=True, text=True,
            )
            self.assertEqual(proc.returncode, 2, proc.stdout)
            self.assertIn("missing coverage", json.loads(proc.stderr)["detail"])
            self.assertFalse(out.exists())

    def test_lcov_only_exempts_nonproduction_sources_from_missing_file_check(self):
        (self.root / "web/rules.test.ts").write_text("test('rules', () => {});\n")
        (self.root / "web/types.d.ts").write_text("declare const fee: number;\n")
        lcov = self.root / "lcov.info"
        lcov.write_text("SF:web/rules.ts\nDA:2,1\nend_of_record\n")
        changed = em._changed_lines_by_file(self.root, self.base_sha)
        self.assertEqual(em.lcov_changed_coverage(lcov, changed)["changed_line"]["numerator"], 1)
        (self.root / "web/new.ts").write_text("export const fee = 42;\n")
        changed = em._changed_lines_by_file(self.root, self.base_sha)
        with self.assertRaisesRegex(ValueError, "missing coverage"):
            em.lcov_changed_coverage(lcov, changed)

    def test_junit_aggregate_outcomes_survive_mixed_inputs(self):
        good = self.root / "good.xml"
        good.write_text('<testsuite><testcase name="ok"/></testsuite>')
        other = self.root / "other.xml"
        merged = self.root / "merged.xml"
        for attr in ("errors", "failures", "skipped", "disabled"):
            with self.subTest(attr=attr):
                other.write_text(f'<testsuites {attr}="1"><testsuite name="bad"/></testsuites>')
                em.merge_junit_xml([other, good], merged)
                parsed = verify.parse_junit(merged)
                self.assertEqual(parsed["::ok"], "PASS")
                self.assertIn("FAIL" if attr in ("errors", "failures") else "SKIPPED", parsed.values())

    def test_suite_errors_without_testcases_are_failures(self):
        raw = self.root / "suite.xml"
        merged = self.root / "merged.xml"
        for xml in ('<testsuites errors="1"/>', '<testsuite errors="1"/>',
                    '<testsuites><testsuite><error message="setup"/></testsuite></testsuites>'):
            with self.subTest(xml=xml):
                raw.write_text(xml)
                em.merge_junit_xml([raw], merged)
                self.assertIn("FAIL", verify.parse_junit(merged).values())
        raw.write_text("<testsuite/>")
        with self.assertRaisesRegex(ValueError, "empty JUnit"):
            verify.parse_junit(raw)

    def test_junit_direct_cases_keep_native_failure(self):
        good, bad, out = (self.root / name for name in ("good.xml", "bad.xml", "merged.xml"))
        good.write_text('<testsuites><testcase name="ok"/></testsuites>')
        bad.write_text('<testsuites><testcase name="bad"><failure/></testcase></testsuites>')
        em.merge_junit_xml([good, bad], out)
        self.assertEqual(verify.parse_junit(out), {"::ok": "PASS", "::bad": "FAIL"})

    def test_jest_run_failures_survive_even_when_assertions_pass(self):
        source = self.root / "jest.json"
        out = self.root / "jest.xml"
        good = {"name": "good", "status": "passed", "failureMessage": "",
                "assertionResults": [{"status": "passed", "fullName": "works"}]}
        for metadata in ({"success": False}, {"numFailedTestSuites": 1},
                         {"numRuntimeErrorTestSuites": 1}, {"numFailedTests": 1},
                         {"wasInterrupted": True}, {"success": True}):
            with self.subTest(metadata=metadata):
                source.write_text(json.dumps({"testResults": [good], **metadata}))
                em.jest_json_to_junit(source, out)
                parsed = verify.parse_junit(out)
                if metadata.get("success"):
                    self.assertEqual(parsed, {"good::works": "PASS"})
                else:
                    self.assertIn("SKIPPED" if metadata.get("wasInterrupted") else "FAIL", parsed.values())

    def test_jest_setup_error_does_not_invent_a_testcase(self):
        source = self.root / "jest.json"
        out = self.root / "jest.xml"
        for row in ({"status": "failed", "assertionResults": []},
                    {"testExecError": {"message": "setup failed"}}, {"failureMessage": "import failed"}):
            with self.subTest(row=row):
                source.write_text(json.dumps({"testResults": [row]}))
                self.assertEqual(em.jest_json_to_junit(source, out)["cases"], 0)
                self.assertEqual(verify.parse_junit(out), {"[suite]::errors": "FAIL"})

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


class EvidenceGateTests(unittest.TestCase):
    """Use the existing synthetic reviewer fixture and the real freeze/run/gate CLI."""

    def fixture(self):
        import test_verify
        f = test_verify.GateTests("test_pass")
        self.addCleanup(f.doCleanups)
        f.setUp()
        f.root = f.root.resolve()
        f.run_dir = f.root / ".specify/verification/runs/test"
        return f

    def test_new_java_before_and_after_staging_fails_the_same_gate(self):
        for staged in (False, True):
            with self.subTest(staged=staged):
                f = self.fixture()
                (f.root / "Calc.java").write_text("class Calc {}\n")
                subprocess.run(["git", "-C", str(f.root), "add", "Calc.java"], check=True)
                subprocess.run(["git", "-C", str(f.root), "commit", "-qm", "base"], check=True)
                for name in ("Calc", "Tax"):
                    (f.root / (name + ".java")).write_text(
                        "class " + name + " { int fee(boolean b) { return b ? 1 : 2; } }\n")
                if staged:
                    subprocess.run(["git", "-C", str(f.root), "add", "Tax.java"], check=True)
                f.plan["baseline"] = "HEAD"
                xml = ('<report><package name=""><sourcefile name="Calc.java">'
                       '<line nr="1" ci="8" cb="2"/></sourcefile><sourcefile name="Tax.java">'
                       '<line nr="1" mi="8" mb="2"/></sourcefile></package></report>')
                pit = '<mutations><mutation status="KILLED"/></mutations>'
                raw = {"api.xml": f.xml, "jacoco.xml": xml, "pit.xml": pit}
                f.job["artifacts"] = ["jacoco.xml", "pit.xml"]
                f.job["argv"] = [sys.executable, "-c",
                                 f"from pathlib import Path\nfor n,v in {raw!r}.items(): "
                                 f"(Path({str(f.run_dir)!r})/n).write_text(v)"]
                f.freeze()
                f.run_job()
                subprocess.run([sys.executable, em.__file__, "changed-coverage", "--root", str(f.root),
                                "--base", "HEAD", "--jacoco", "jacoco.xml", "--pit", "pit.xml",
                                "--write-metrics", "metrics.json"], cwd=f.run_dir, check=True, capture_output=True)
                f.gate("FAIL", 1)
                result = json.loads((f.run_dir / "gate.json").read_text())
                for key in ("changed_line", "changed_branch"):
                    self.assertEqual(result["metrics"][key]["actual"], 50)
                    self.assertIn(key + ": metric below minimum", result["failures"])

    def test_zero_exit_does_not_hide_junit_or_jest_suite_failure(self):
        jest = {"testResults": [
            {"name": "Demo", "status": "passed", "assertionResults": [{"fullName": "works", "status": "passed"}]},
            {"name": "broken", "status": "failed", "message": "setup failed", "assertionResults": []},
        ]}
        for flag, name, raw in (
            ("--input-glob", "raw.xml", '<testsuites errors="1"><testsuite>'
             '<testcase classname="Demo" name="works"/></testsuite></testsuites>'),
            ("--jest-json", "raw.json", json.dumps(jest)),
        ):
            with self.subTest(flag=flag):
                f = self.fixture()
                f.job["artifacts"].append(name)
                args = [sys.executable, em.__file__, "merge-junit", flag, str(f.run_dir / name),
                        "--output", str(f.run_dir / "api.xml")]
                f.job["argv"][-1] += (f"\nPath({str(f.run_dir / name)!r}).write_text({raw!r})"
                                      f"\nimport subprocess\nsubprocess.run({args!r}, check=True)")
                f.freeze()
                f.run_job()
                f.gate("FAIL", 1)
                result = json.loads((f.run_dir / "gate.json").read_text())
                self.assertEqual(result["job_statuses"]["api"], "FAIL")


if __name__ == "__main__":
    unittest.main()
