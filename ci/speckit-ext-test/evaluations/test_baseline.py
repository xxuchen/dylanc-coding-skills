import copy
import subprocess
import tempfile
import unittest
from pathlib import Path
from baseline import checkout_identity, normalize_usage, sha


class BaselineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.git("init", "-q")
        self.git("config", "user.email", "evaluation@example.invalid")
        self.git("config", "user.name", "Evaluation Fixture")
        (self.repo / "tracked.txt").write_text("baseline\n", encoding="utf-8")
        (self.repo / ".gitignore").write_text("ignored.txt\n", encoding="utf-8")
        self.git("add", ".")
        self.git("commit", "-qm", "baseline")
        self.commit = self.git("rev-parse", "HEAD").strip()
        self.raw = self.root / "usage.json"
        self.raw.write_text('{"synthetic": true}', encoding="utf-8")
        self.data = {"schema_version": 1, "complete": True, "review_ref": "fixture",
                     "expected_call_ids": ["parent", "child"], "events": [
                         {"call_id": "parent", "session_id": "s1", "input_tokens": 100,
                          "output_tokens": 20, "raw_ref": "usage.json", "raw_sha256": sha(self.raw)},
                         {"call_id": "child", "session_id": "s2", "input_tokens": 50,
                          "output_tokens": 10, "raw_ref": "usage.json", "raw_sha256": sha(self.raw)}]}

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.repo), *args], text=True,
                                       stderr=subprocess.STDOUT)

    def test_clean_checkout(self):
        a = checkout_identity(self.repo, self.commit)
        self.assertEqual(a["commit"], self.commit)
        self.assertEqual(a["tracked_files"], 2)
        self.assertEqual(a, checkout_identity(self.repo, self.commit))

    def test_wrong_commit(self):
        with self.assertRaises(ValueError):
            checkout_identity(self.repo, "0" * 40)

    def test_modified_checkout(self):
        (self.repo / "tracked.txt").write_text("modified", encoding="utf-8")
        with self.assertRaises(ValueError):
            checkout_identity(self.repo, self.commit)

    def test_untracked_checkout(self):
        (self.repo / "extra.txt").write_text("unexpected", encoding="utf-8")
        with self.assertRaises(ValueError):
            checkout_identity(self.repo, self.commit)

    def test_ignored_checkout(self):
        (self.repo / "ignored.txt").write_text("hidden", encoding="utf-8")
        with self.assertRaises(ValueError):
            checkout_identity(self.repo, self.commit)

    def test_hidden_index_flag(self):
        self.git("update-index", "--assume-unchanged", "tracked.txt")
        with self.assertRaises(ValueError):
            checkout_identity(self.repo, self.commit)

    def test_usage_top_level_must_be_object(self):
        with self.assertRaisesRegex(ValueError, "usage record must be an object"):
            normalize_usage([], self.root)

    def test_usage_events_must_be_an_array_of_objects(self):
        self.data["events"] = ["not-an-event"]
        with self.assertRaisesRegex(ValueError, "invalid usage event"):
            normalize_usage(self.data, self.root)

    def test_usage_all_calls(self):
        r = normalize_usage(self.data, self.root)
        self.assertEqual(r["tokens"], 180)
        self.assertFalse(r["release_authorized"])

    def test_missing_child(self):
        self.data["events"].pop()
        self.assertIsNone(normalize_usage(self.data, self.root)["tokens"])

    def test_completeness_unknown(self):
        self.data["complete"] = False
        self.assertIsNone(normalize_usage(self.data, self.root)["tokens"])

    def test_duplicate_usage(self):
        self.data["events"].append(copy.deepcopy(self.data["events"][0]))
        with self.assertRaises(ValueError):
            normalize_usage(self.data, self.root)

    def test_unexpected_call(self):
        self.data["events"][0]["call_id"] = "unknown"
        with self.assertRaises(ValueError):
            normalize_usage(self.data, self.root)

    def test_invalid_count(self):
        self.data["events"][0]["input_tokens"] = -1
        with self.assertRaises(ValueError):
            normalize_usage(self.data, self.root)

    def test_tampered_usage(self):
        self.raw.write_text("tampered", encoding="utf-8")
        with self.assertRaises(ValueError):
            normalize_usage(self.data, self.root)

    def test_path_escape(self):
        self.data["events"][0]["raw_ref"] = "../usage.json"
        with self.assertRaises(ValueError):
            normalize_usage(self.data, self.root)

    def test_no_events_never_measured(self):
        self.data["events"] = []
        self.data["expected_call_ids"] = []
        self.assertIsNone(normalize_usage(self.data, self.root)["tokens"])


if __name__ == "__main__":
    unittest.main()
