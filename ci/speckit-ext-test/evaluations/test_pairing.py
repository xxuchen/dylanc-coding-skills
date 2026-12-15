import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from pairing import OLD, validate_pair


def capture(arm, skill_commit, project_commit="1" * 40, task="a" * 64):
    return {
        "schema_version": 1, "status": "CAPTURED_NOT_RUN", "arm": arm,
        "skill": {"commit": skill_commit, "content_sha256": "b" * 64,
                  "tracked_files": 4, "scope": "skills/speckit-ext-test"},
        "project": {"commit": project_commit, "content_sha256": "c" * 64,
                    "tracked_files": 12, "scope": "."},
        "host": "Codex", "host_version": "1.2.3", "model": "model-x",
        "environment": "env-1", "case_id": "case-1", "replicate": 1,
        "task_sha256": task, "tokens": None, "release_authorized": False,
    }


class PairingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.old_path = self.root / "old.json"
        self.new_path = self.root / "new.json"
        self.old = capture("old", OLD)
        self.new = capture("new", "2" * 40)

    def write(self):
        self.old_path.write_text(json.dumps(self.old), encoding="utf-8")
        self.new_path.write_text(json.dumps(self.new), encoding="utf-8")

    def pair(self):
        self.write()
        return validate_pair(self.old_path, self.new_path)

    def test_matching_captures_pair(self):
        result = self.pair()
        self.assertEqual(result["status"], "MATCHED_CAPTURE_ONLY")
        self.assertEqual(len(result["pair_id"]), 64)
        self.assertFalse(result["release_authorized"])

    def test_pair_id_is_deterministic(self):
        first = self.pair()["pair_id"]
        self.assertEqual(first, self.pair()["pair_id"])

    def test_skill_scope_mismatch_blocks(self):
        self.new["skill"]["scope"] = "different-scope"
        with self.assertRaisesRegex(ValueError, "skill.scope"):
            self.pair()

    def test_pair_id_changes_when_candidate_skill_changes(self):
        first = self.pair()["pair_id"]
        self.new["skill"]["commit"] = "4" * 40
        second = self.pair()["pair_id"]
        self.assertNotEqual(first, second)

    def test_project_commit_mismatch_blocks(self):
        self.new["project"]["commit"] = "9" * 40
        with self.assertRaisesRegex(ValueError, "project.commit"):
            self.pair()

    def test_project_content_mismatch_blocks(self):
        self.new["project"]["content_sha256"] = "d" * 64
        with self.assertRaisesRegex(ValueError, "project.content_sha256"):
            self.pair()

    def test_task_mismatch_blocks(self):
        self.new["task_sha256"] = "e" * 64
        with self.assertRaisesRegex(ValueError, "task_sha256"):
            self.pair()

    def test_host_or_model_mismatch_blocks(self):
        self.new["model"] = "different-model"
        with self.assertRaisesRegex(ValueError, "model"):
            self.pair()

    def test_replicate_mismatch_blocks(self):
        self.new["replicate"] = 2
        with self.assertRaisesRegex(ValueError, "replicate"):
            self.pair()

    def test_old_arm_must_be_pinned(self):
        self.old["skill"]["commit"] = "3" * 40
        with self.assertRaisesRegex(ValueError, "pinned baseline"):
            self.pair()

    def test_new_arm_must_differ(self):
        self.new["skill"]["commit"] = OLD
        with self.assertRaisesRegex(ValueError, "must differ"):
            self.pair()

    def test_wrong_arm_blocks(self):
        self.new["arm"] = "old"
        with self.assertRaisesRegex(ValueError, "expected new"):
            self.pair()

    def test_pre_run_manifest_required(self):
        self.new["status"] = "COMPLETED"
        with self.assertRaisesRegex(ValueError, "pre-run"):
            self.pair()

    def test_invalid_digest_blocks(self):
        self.new["task_sha256"] = "not-a-digest"
        with self.assertRaisesRegex(ValueError, "task digest"):
            self.pair()

    def test_cli_writes_pair_manifest(self):
        self.write()
        output = self.root / "pair.json"
        script = Path(__file__).with_name("pairing.py")
        result = subprocess.run(
            [sys.executable, str(script), "--old", str(self.old_path),
             "--new", str(self.new_path), "--output", str(output)],
            capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(data["status"], "MATCHED_CAPTURE_ONLY")

    def test_cli_mismatch_fails_without_output(self):
        self.new["task_sha256"] = "e" * 64
        self.write()
        output = self.root / "must-not-exist.json"
        script = Path(__file__).with_name("pairing.py")
        result = subprocess.run(
            [sys.executable, str(script), "--old", str(self.old_path),
             "--new", str(self.new_path), "--output", str(output)],
            capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertFalse(output.exists())

    def test_pair_keeps_limits_explicit(self):
        result = self.pair()
        self.assertGreaterEqual(len(result["limitations"]), 4)
        self.assertEqual(result["status"], "MATCHED_CAPTURE_ONLY")


if __name__ == "__main__":
    unittest.main()
