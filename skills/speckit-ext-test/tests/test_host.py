"""Host boundary checks use only stdlib. No external client or account needed."""
from pathlib import Path
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

SKILL = Path(__file__).resolve().parents[1]
SCRIPTS = SKILL / "scripts"


class HostBoundary(unittest.TestCase):
    def call(self, work, script, *args, marker=None, extra=None):
        env = dict(os.environ)
        env.pop("CLAUDECODE", None)
        if marker is not None:
            env["CLAUDECODE"] = marker
        if extra:
            env.update(extra)
        return subprocess.run([sys.executable, "-B", str(SCRIPTS / script), *args],
                              cwd=work, capture_output=True, encoding="utf-8", env=env, timeout=15)

    def assert_refused(self, result):
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertEqual(json.loads(result.stderr), {"status":"BLOCKED", "reason":"unsupported_host"})

    def test_all_cli(self):
        entries = sorted(f.name for f in SCRIPTS.glob("*.py")
                         if re.search(r"^if __name__\s*==", f.read_text(encoding="utf-8"), re.M))
        self.assertTrue({"setup.py","knowledge.py","report.py","verify.py"}.issubset(entries))
        with tempfile.TemporaryDirectory() as working:
            for script in entries:
                with self.subTest(script=script):
                    self.assert_refused(self.call(working, script, "--help", marker="1"))
            self.assertFalse(list(Path(working).iterdir()))

    def test_init_refused_before_writes(self):
        with tempfile.TemporaryDirectory() as working:
            self.assert_refused(self.call(working, "setup.py", "init", "--root", ".", marker="1"))
            self.assertFalse(list(Path(working).iterdir()))

    def test_blocked_before_project_discovery(self):
        with tempfile.TemporaryDirectory() as working:
            self.assert_refused(self.call(working, "preflight.py", "--target", "example", marker="1"))
            self.assert_refused(self.call(working, "report.py", "finish", "--run-id", "example", marker="1"))
            self.assertFalse(list(Path(working).iterdir()))

    def test_model_choice_and_normal_hosts(self):
        with tempfile.TemporaryDirectory() as working:
            for marker in (None, "0"):
                result = self.call(working, "business_checks.py", "--boundaries",
                                   marker=marker, extra={"ANTHROPIC_MODEL":"claude"})
                self.assertEqual(result.returncode, 0,result.stderr)
                self.assertTrue(json.loads(result.stdout))
            for script in ("setup.py","report.py","preflight.py","verify.py","design_docs.py"):
                self.assertEqual(self.call(working,script,"--help").returncode,0)

    def test_library_import_is_unchanged(self):
        with tempfile.TemporaryDirectory() as working:
            f = Path(working)/"consumer.py"
            f.write_text("import sys\nsys.path.insert(0,sys.argv[1])\nimport knowledge, report\n",encoding="utf-8")
            result=subprocess.run([sys.executable,"-B",str(f),str(SCRIPTS)],cwd=working,
                                  env=dict(os.environ,CLAUDECODE="1"),capture_output=True,timeout=15)
            self.assertEqual(result.returncode,0,result.stderr)

if __name__ == "__main__":
    unittest.main()
