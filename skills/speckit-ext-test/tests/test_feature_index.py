"""Focused lightweight knowledge and directed regression checks using real Git."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import feature_index as f


class FeatureIndexTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.git("init", "-q")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        self.rows = []
        for key, deps in (("quote", ["shared"]), ("order", ["quote"]),
                          ("tracking", []), ("shared", []), ("other", ["shared"])):
            name = key + ".py"
            (self.root / name).write_text(key + "\n", encoding="utf-8")
            self.rows.append({"id": key, "name": key, "sources": {name: f.source_hash(self.root, name)},
                              "tests": [], "depends_on": deps})
        self.save()
        self.git("add", ".")
        self.git("commit", "-qm", "base")
        self.base = self.git("rev-parse", "HEAD").strip()

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.root), *args], text=True)

    def save(self):
        path = self.root / f.INDEX
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"version": 1, "features": self.rows}), encoding="utf-8")

    def change(self, name):
        (self.root / name).write_text("modified\n", encoding="utf-8")

    def query(self, target="quote"):
        return f.query(self.root, target, self.base)

    def test_unrelated_change_keeps_target_source_match(self):
        self.change("tracking.py")
        data = self.query()
        rows = {r["id"]: r for r in data["records"]}
        self.assertEqual(rows["quote"]["state"], "SOURCE_MATCH")
        self.assertEqual(set(data["regression_candidates"]), {"quote", "tracking"})
        self.assertNotIn("other", data["regression_candidates"])
        self.assertNotIn("shared", data["regression_candidates"])
        self.assertEqual(data["coverage"], "UNKNOWN")

    def test_changed_consumer_does_not_expand_to_shared_sibling(self):
        self.change("quote.py")
        data = self.query()
        self.assertEqual(set(data["regression_candidates"]), {"quote", "order"})
        self.assertEqual(data["context_only"], ["shared"])

    def test_changed_shared_dependency_expands_to_consumers(self):
        self.change("shared.py")
        data = self.query()
        self.assertEqual(set(data["regression_candidates"]), {"shared", "quote", "order", "other"})
        self.assertNotIn("tracking", data["regression_candidates"])

    def test_unmapped_new_path_requires_review(self):
        self.change("new_api.py")
        data = self.query()
        self.assertIn("new_api.py", data["unmapped_paths"])
        self.assertTrue(any("unmapped" in x for x in data["review_reasons"]))
        self.assertEqual(data["status"], "REVIEW_REQUIRED")

    def test_old_fingerprint_detects_drift_even_after_commit(self):
        self.change("quote.py")
        self.git("add", ".")
        self.git("commit", "-qm", "change")
        data = f.query(self.root, "quote", self.git("rev-parse", "HEAD").strip())
        self.assertEqual(set(data["regression_candidates"]), {"quote", "order"})
        self.assertIn("order", data["uninspected_candidates"])

    def test_deleted_source_and_missing_target(self):
        (self.root / "quote.py").unlink()
        data = self.query()
        self.assertIn("quote.py", next(r for r in data["records"] if r["id"] == "quote")["changed_sources"])
        self.assertTrue(self.query("missing")["review_reasons"])


    def test_dependency_cycle_is_reported_as_unresolved(self):
        self.rows[0]["depends_on"] = ["shared"]
        self.rows[3]["depends_on"] = ["quote"]
        self.save()
        data = self.query()
        self.assertEqual(data["dependency_cycles"], [["quote", "shared"]])
        self.assertTrue(any("cyclic feature dependencies" in x for x in data["review_reasons"]))
        self.assertEqual(data["status"], "REVIEW_REQUIRED")

    def test_acyclic_index_reports_no_dependency_cycles(self):
        data = self.query()
        self.assertEqual(data["dependency_cycles"], [])

    def test_unrelated_dependency_cycle_does_not_pollute_target_review(self):
        self.rows[0]["depends_on"] = ["shared"]
        self.rows[3]["depends_on"] = ["quote"]
        self.save()
        data = self.query("tracking")
        self.assertEqual(data["dependency_cycles"], [])
        self.assertFalse(any("cyclic feature dependencies" in x for x in data["review_reasons"]))

    def test_deep_dependency_graph_does_not_use_python_recursion(self):
        rows = {}
        size = 1500
        for i in range(size):
            rows[str(i)] = {"depends_on": [str(i + 1)] if i + 1 < size else ["0"]}
        self.assertEqual(f.dependency_cycles(rows), [sorted(str(i) for i in range(size))])

    def test_changed_consumer_does_not_mark_its_prerequisite_as_affected(self):
        self.change("order.py")
        data = self.query("order")
        self.assertEqual(data["direct_changes"], ["order"])
        self.assertEqual(data["regression_candidates"], ["order"])
        states = {row["id"]: row["state"] for row in data["records"]}
        self.assertEqual(states["order"], "REVIEW_CHANGED")
        self.assertEqual(states["quote"], "SOURCE_MATCH")
        self.assertEqual(states["shared"], "SOURCE_MATCH")

    def test_ambiguous_feature_name_requires_review(self):
        path = "quote_alt.py"
        (self.root / path).write_text("alternate quote\\n", encoding="utf-8")
        self.rows.append({"id": "quote-alt", "name": "quote", "sources": {
            path: f.source_hash(self.root, path)}, "tests": [], "depends_on": []})
        self.save()
        data = self.query("quote")
        self.assertEqual(data["selected"], ["quote", "quote-alt"])
        self.assertTrue(any("ambiguous target" in x for x in data["review_reasons"]))
        self.assertEqual(data["status"], "REVIEW_REQUIRED")

    def test_unknown_dependency_reference_rejected(self):
        self.rows[0]["depends_on"] = ["missing-feature"]
        self.save()
        with self.assertRaisesRegex(ValueError, "unknown/self dependency"):
            self.query()

    def test_disconnected_dependency_cycles_are_deterministic(self):
        rows = {
            "d": {"depends_on": ["c"]},
            "c": {"depends_on": ["d"]},
            "b": {"depends_on": ["a"]},
            "a": {"depends_on": ["b"]},
        }
        self.assertEqual(f.dependency_cycles(rows), [["a", "b"], ["c", "d"]])

    def test_all_and_unsafe_source(self):
        self.assertEqual(len(self.query("all")["regression_candidates"]), 5)
        self.rows[0]["sources"]["../outside"] = "a" * 64
        self.save()
        with self.assertRaises(ValueError):
            self.query()

    def test_noncanonical_source_path_alias_is_rejected(self):
        self.rows[0]["sources"]["./quote.py"] = self.rows[0]["sources"].pop("quote.py")
        self.save()
        with self.assertRaisesRegex(ValueError, "unsafe relative path"):
            self.query()

    def test_duplicate_dependency_edges_are_rejected(self):
        self.rows[0]["depends_on"] = ["shared", "shared"]
        self.save()
        with self.assertRaisesRegex(ValueError, "invalid feature list: depends_on"):
            self.query()

    def test_invalid_notes_metadata_is_rejected(self):
        self.rows[0]["notes"] = {"unexpected": "object"}
        self.save()
        with self.assertRaisesRegex(ValueError, "invalid bounded metadata"):
            self.query()

    def test_cli_surfaces_safe_value_error_detail_and_redacts_secrets(self):
        self.rows[0]["sources"]["quote.py"] = "bad-hash"
        self.save()
        proc = subprocess.run(
            [sys.executable, str(Path(f.__file__).resolve()), "query", "--root", str(self.root), "--target", "quote"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(proc.returncode, 2)
        err = json.loads(proc.stderr)
        self.assertEqual(err["status"], "INDEX_UNAVAILABLE")
        self.assertEqual(err["error_type"], "ValueError")
        self.assertIn("invalid source fingerprint", err.get("detail", ""))
        self.assertEqual(f._safe_detail(json.JSONDecodeError("bad", "secret_body", 0)), "invalid JSON")
        redacted = f._safe_detail(ValueError("bad https://secret.example/tok C:\\Users\\x\\a.txt SuperSecretTokenValue1234567890"))
        self.assertNotIn("secret.example", redacted)
        self.assertNotIn("C:\\Users", redacted)
        self.assertNotIn("SuperSecretTokenValue1234567890", redacted)


if __name__ == "__main__":
    unittest.main()
