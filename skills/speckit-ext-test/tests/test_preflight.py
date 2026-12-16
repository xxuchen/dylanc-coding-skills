import json
from pathlib import Path
import subprocess
import sys
import unittest

import test_feature_index
import test_verify

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import preflight


class PreflightTests(unittest.TestCase):
    def setUp(self):
        self.h = test_feature_index.FeatureIndexTests()
        self.h.setUp()
        self.addCleanup(self.h.doCleanups)
        self.root = self.h.root

    def test_real_layers_consumers_and_unmapped(self):
        spec = self.root / "specs/quote/spec.md"
        spec.parent.mkdir(parents=True)
        spec.write_text("Approved FR-001", encoding="utf-8")
        self.h.change("quote.py")
        self.h.git("add", "quote.py")
        (self.root / "quote.py").write_text("worktree change")
        (self.root / "unknown.vue").write_text("test")
        (self.root / ".env").write_text("DO_NOT_PRINT")
        data = preflight.inventory(self.root, "spec=quote", self.h.base)
        self.assertEqual(data["web"], "required")
        self.assertEqual(data["config"], "missing")
        self.assertIn(["candidate", "specs/quote/spec.md"], data["items"])
        self.assertIn(["regression_candidates", "order"], data["items"])
        self.assertIn(["context_only", "shared"], data["items"])
        self.assertIn(["change", "quote.py", ["staged:M", "worktree:M"]], data["items"])
        self.assertIn(["unmapped", "unknown.vue", ["untracked:?"]], data["items"])
        self.assertNotIn(".env", str(data))
        self.assertIn("sensitive", str(data["review"]))

    def test_static_config_does_not_invoke_probe(self):
        cfg = self.root / preflight.setup.CONFIG
        cfg.write_text(json.dumps({"version": 2, "environment": {"name": "dev"},
            "readiness": {"assessment_complete": True, "capabilities": [
                {"id": "http", "reason": "test", "required": True, "probe_ids": ["probe1"]}],
                "probes": [{"id": "probe1", "kind": "smoke", "argv": [sys.executable, "-c",
                    "from pathlib import Path; Path('DO_NOT_INVOKE').touch()"]}]}}))
        p = subprocess.run([sys.executable, preflight.__file__, "--root", str(self.root),
                            "--target", "quote", "--base", self.h.base], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        data = json.loads(p.stdout)
        self.assertEqual(data["status"], "REVIEW_REQUIRED")
        self.assertEqual(data["config"], "static_only")
        self.assertFalse(data["probes_run"])
        self.assertNotIn("DO_NOT_INVOKE", p.stdout)
        self.assertFalse((self.root / "DO_NOT_INVOKE").exists())

    def test_invalid_index_still_lists_git_and_bug(self):
        (self.root / preflight.feature_index.INDEX).write_text("{")
        bug = self.root / ".specify/bugs/pricing/assessment.md"
        bug.parent.mkdir(parents=True)
        bug.write_text("bug")
        data = preflight.inventory(self.root, "bug=pricing", None)
        self.assertIn(["candidate", ".specify/bugs/pricing/assessment.md"], data["items"])
        self.assertIn("no confirmed comparison base", data["review"])
        self.assertIn("index unavailable", str(data["review"]))

    def test_multiple_pages_without_losing_paths_or_dumping_source(self):
        for i in range(160):
            (self.root / ("unmapped-file-%03d.java" % i)).write_text("PRIVATE CONTENT")
        start, found = 0, []
        while start is not None:
            data = preflight.inventory(self.root, "all", self.h.base, start)
            self.assertLess(len(preflight.compact(data)), 5000)
            self.assertNotIn("PRIVATE CONTENT", str(data))
            found += [row[1] for row in data["items"] if row[0] == "unmapped"]
            start = data["next_offset"]
        self.assertEqual(len(found), 160)
        self.assertEqual(len(set(found)), 160)


class DraftTests(unittest.TestCase):
    def setUp(self):
        self.h = test_verify.GateTests()
        self.h.setUp()
        self.addCleanup(self.h.doCleanups)
        self.h.freeze()
        self.root = self.h.root.resolve()
        self.dest = self.h.run_dir.parent / "next"
        self.dest.mkdir()

    def test_seed_has_no_approval_commands_or_pass(self):
        result = preflight.seed(self.root, "fixture", "test", "next")
        draft = json.loads((self.dest / "test-matrix.json").read_text())
        self.assertEqual(result["status"], "UNREVIEWED_DRAFT")
        self.assertEqual(draft["review"], {})
        self.assertEqual(len(draft["cases"]), 1)
        self.assertNotIn("argv", str(draft))
        self.assertFalse((self.dest / "plan.json").exists())
        with self.assertRaises(ValueError):
            preflight.seed(self.root, "fixture", "test", "next")

    def test_refuse_wrong_target_and_changed_authority(self):
        with self.assertRaises(ValueError):
            preflight.seed(self.root, "different", "test", "next")
        (self.root / "spec.md").write_text("changed")
        with self.assertRaisesRegex(ValueError, "authority changed"):
            preflight.seed(self.root, "fixture", "test", "next")
        self.assertFalse(any(self.dest.iterdir()))

    def test_refuse_modified_matrix(self):
        (self.h.run_dir / "test-matrix.json").write_text("{}")
        with self.assertRaises(ValueError):
            preflight.seed(self.root, "fixture", "test", "next")


class ProbeBundle(unittest.TestCase):
    def test_allow_only_exact_reviewed_config_and_first_page(self):
        h = test_feature_index.FeatureIndexTests()
        h.setUp()
        self.addCleanup(h.doCleanups)
        root = h.root.resolve()
        config = root / preflight.setup.CONFIG
        marker = root / "ran.txt"
        raw = {"version":2, "environment":{"name":"dev"},
               "readiness":{"assessment_complete":True,"capabilities":[
                 {"id":"test","required":True,"reason":"probe","probe_ids":["probe"]}],
                 "probes":[{"id":"probe","kind":"health","argv":[sys.executable, "-c",
                    "from pathlib import Path; Path('ran.txt').touch(); print('PRIVATE')"]}]}}
        config.write_text(json.dumps(raw), encoding="utf-8")
        digest = preflight.r.digest(config)
        cmd = [sys.executable,preflight.__file__,"--root",str(root),"--target","quote",
               "--base",h.base,"--probe-config-sha256"]
        for args in (["wrong"],[digest,"--offset","1"]):
            self.assertEqual(subprocess.run(cmd+args,capture_output=True).returncode,2)
            self.assertFalse(marker.exists())
        p = subprocess.run(cmd+[digest],capture_output=True,text=True)
        self.assertEqual(p.returncode,0,p.stderr)
        self.assertEqual(json.loads(p.stdout)["readiness"]["status"],"READY")
        self.assertTrue(marker.is_file())
        self.assertNotIn("PRIVATE",p.stdout)
        raw["readiness"]["probes"][0]["argv"][-1] = "raise SystemExit(1)"
        config.write_text(json.dumps(raw), encoding="utf-8")
        p = subprocess.run(cmd+[preflight.r.digest(config)],capture_output=True,text=True)
        self.assertEqual(p.returncode,2)
        self.assertEqual(json.loads(p.stdout)["status"],"BLOCKED")
