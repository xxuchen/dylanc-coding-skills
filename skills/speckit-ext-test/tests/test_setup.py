"""Synthetic disposable repo tests for setup.py."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "setup.py"


class SetupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        self.config = self.root / ".specify/verification/config.json"

    def call(self, *args):
        return subprocess.run([sys.executable, str(SCRIPT), *args, "--root", str(self.root)],
                              capture_output=True, text=True)

    def init(self):
        p = self.call("init")
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(self.config.read_text())

    def put(self, data):
        self.config.write_text(json.dumps(data), encoding="utf-8")

    def reviewed(self, code="pass"):
        data = self.init()
        data["environment"].update(approved=True, approval_reference="synthetic fixture")
        data["readiness"] = {"assessment_complete": True,
                             "capabilities": [{"id": "unit", "required": True,
                                               "reason": "fixture", "probe_ids": ["unit"]}],
                             "probes": [{"id": "unit", "kind": "smoke",
                                         "argv": [sys.executable, "-c", code]}]}
        self.put(data)
        return data

    def test_inventory(self):
        (self.root / "pom.xml").write_text("<project/>")
        (self.root / "package.json").write_text('{"devDependencies":{"vitest":"1"}}')
        (self.root / "pnpm-lock.yaml").touch()
        p = self.call("inventory")
        self.assertEqual(p.returncode, 0, p.stderr)
        data = json.loads(p.stdout)
        self.assertEqual({m["stack"] for m in data["manifests"]}, {"java-maven", "node"})
        self.assertIn("pnpm-lock.yaml", data["lockfiles_and_wrappers"])
        self.assertFalse(self.config.exists())

    def test_inventory_catalog_includes_missing_and_optional_tools(self):
        p = self.call("inventory")
        self.assertEqual(p.returncode, 0, p.stderr)
        items = json.loads(p.stdout)["tool_catalog"]
        catalog = {item["id"]: item for item in items}
        self.assertEqual(len(catalog), len(items))
        self.assertTrue({"git", "python", "junit", "jacoco", "pit", "playwright",
                         "chromium", "k6", "jmeter", "zap"}.issubset(catalog))
        self.assertTrue(all(item["installation_status"] == "UNKNOWN" for item in items))
        self.assertTrue(all("requirement" in item and "path_hits" in item for item in items))
        self.assertFalse(self.config.exists())

    def test_init_is_idempotent(self):
        data = self.init()
        self.assertEqual(data["version"], 2)
        data["custom"] = "preserved"
        self.put(data)
        before = self.config.read_bytes()
        self.init()
        self.assertEqual(self.config.read_bytes(), before)

    def test_doctor_missing_config(self):
        self.assertEqual(self.call("doctor").returncode, 2)
        self.assertFalse(self.config.exists())

    def test_draft_blocks_probe(self):
        self.init()
        self.assertEqual(self.call("doctor").returncode, 2)

    def test_doctor_default_does_not_execute(self):
        marker = self.root / "marker"
        self.reviewed("from pathlib import Path; Path('marker').touch()")
        p = self.call("doctor")
        self.assertEqual(p.returncode, 2)
        self.assertFalse(marker.exists())

    def test_explicit_probe(self):
        self.reviewed()
        p = self.call("doctor", "--probe", "unit")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout)["status"], "PROBE_PASS")

    def test_all_probes_ready(self):
        self.reviewed()
        p = self.call("doctor", "--probe-all")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout)["status"], "READY")

    def test_all_probes_blocked_on_failure(self):
        self.reviewed("raise SystemExit(1)")
        p = self.call("doctor", "--probe-all")
        self.assertEqual(p.returncode, 2)
        self.assertEqual(json.loads(p.stdout)["status"], "BLOCKED")

    def test_failed_probe(self):
        self.reviewed("raise SystemExit(1)")
        self.assertEqual(self.call("doctor", "--probe", "unit").returncode, 2)

    def test_unapproved_environment(self):
        data = self.reviewed()
        data["environment"]["approved"] = False
        self.put(data)
        self.assertEqual(self.call("doctor", "--probe", "unit").returncode, 2)

    def test_outside_cwd_rejected(self):
        data = self.reviewed()
        data["readiness"]["probes"][0]["cwd"] = ".."
        self.put(data)
        self.assertEqual(self.call("doctor", "--probe", "unit").returncode, 2)

    def test_v1_preserved_and_blocks(self):
        self.init()
        self.put({"version": 1, "custom": True})
        self.assertEqual(self.init()["version"], 1)
        self.assertEqual(self.call("doctor").returncode, 2)


if __name__ == "__main__":
    unittest.main()
