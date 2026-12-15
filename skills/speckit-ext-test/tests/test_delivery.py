"""Standalone copy smoke: no actual Coding Agent installation claim."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


class DeliveryTests(unittest.TestCase):
    def test_copy_to_path_with_spaces_resolves_bundled_scripts_and_assets(self):
        source=Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory(prefix="skill delivery ") as tmp:
            base=Path(tmp).resolve()
            skill=base/"isolated skill folder"/"speckit-ext-test"
            shutil.copytree(source,skill,ignore=shutil.ignore_patterns("__pycache__","*.pyc"))
            project=base/"consumer project"
            project.mkdir()
            subprocess.run(["git","-C",str(project),"init","-q"],check=True)
            (project/"spec.md").write_text("# Example\nFR-001: Example\n",encoding="utf-8")
            for name in ("SKILL.md","README.md","LICENSE","agents/openai.yaml","assets/tool-catalog.json",
                         "assets/project-config.example.json","references/project-knowledge.md",
                         "references/runtime-controls.md"):
                self.assertTrue((skill/name).is_file(),name)
            for script in ("verify.py","report.py","maintain.py","design_docs.py","knowledge.py"):
                cmd=[sys.executable,str(skill/"scripts"/script),"--help"]
                out=subprocess.run(cmd,cwd=project,capture_output=True,timeout=30)
                self.assertEqual(out.returncode,0,(script,out.stderr))
            cmd=[sys.executable,str(skill/"scripts/setup.py"),"inventory","--root",str(project)]
            out=subprocess.run(cmd,cwd=project,capture_output=True,timeout=30)
            self.assertEqual(out.returncode,0,out.stderr)
            self.assertIn("tool_catalog",json.loads(out.stdout))
            cmd=[sys.executable,str(skill/"scripts/setup.py"),"init","--root",str(project)]
            out=subprocess.run(cmd,cwd=project,capture_output=True,timeout=30)
            self.assertEqual(out.returncode,0,out.stderr)
            config=project/".specify/verification/config.json"
            original=config.read_bytes()
            out=subprocess.run(cmd,cwd=project,capture_output=True,timeout=30)
            self.assertEqual(out.returncode,0,out.stderr)
            self.assertEqual(config.read_bytes(),original)



    def test_new_lightweight_maintain_uses_core_flow(self):
        source=Path(__file__).resolve().parents[1]
        skill=(source/"SKILL.md").read_text(encoding="utf-8")
        core=(source/"references"/"core-workflow.md").read_text(encoding="utf-8")
        legacy=(source/"references"/"maintenance.md").read_text(encoding="utf-8")
        self.assertIn("New lightweight projects",skill)
        self.assertIn("bare `maintain` is equivalent to `maintain all`",skill)
        self.assertIn("Do not invoke `scripts/maintain.py`",skill)
        self.assertIn("maintain all",core)
        self.assertIn("legacy managed-catalog maintenance contract",core)
        self.assertIn("Legacy managed-catalog path only",legacy)
        self.assertIn("do not create a catalog merely to run maintenance",legacy)

    def test_ascii_console_preserves_chinese_json_values(self):
        source=Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory(prefix="skill console ") as tmp:
            project=Path(tmp).resolve()/"中文项目"
            project.mkdir()
            subprocess.run(["git","-C",str(project),"init","-q"],check=True)
            spec=project/"specs"/"中文需求"/"spec.md"
            spec.parent.mkdir(parents=True)
            spec.write_text("# 中文需求\nFR-001: Example\n",encoding="utf-8")
            subprocess.run(["git","-C",str(project),"add","--","specs"],check=True)
            env=dict(os.environ,PYTHONIOENCODING="ascii")
            for script,action,expected in (
                ("setup.py","inventory","tool_catalog"),
                ("knowledge.py","scan","records"),
            ):
                out=subprocess.run([sys.executable,str(source/"scripts"/script),action,
                                    "--root",str(project)],cwd=project,env=env,
                                   capture_output=True,timeout=30)
                self.assertEqual(out.returncode,0,(script,out.stderr))
                data=json.loads(out.stdout.decode("ascii"))
                self.assertIn(expected,data)
                if script=="knowledge.py":
                    self.assertTrue(any(r["path"]=="specs/中文需求/spec.md"
                                        for r in data["records"]["items"]))


if __name__=="__main__":
    unittest.main()
