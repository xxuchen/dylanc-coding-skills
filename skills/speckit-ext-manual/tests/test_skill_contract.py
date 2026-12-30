from pathlib import Path
import re
import unittest


SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = SKILL_DIR.parents[1]


class ManualSkillContractTests(unittest.TestCase):
    def read(self, relative):
        return (SKILL_DIR / relative).read_text(encoding="utf-8")

    def test_unsupported_host_stops_before_any_work(self):
        anchors = {
            "speckit-ext-manual": "Read [workflow]",
            "speckit-ext-git-finish": "Match the entire trimmed argument",
            "speckit-ext-test": "Empty input shows usage only",
        }
        for name, first_action in anchors.items():
            with self.subTest(skill=name):
                entry = (REPO_ROOT / "skills" / name / "SKILL.md").read_text(encoding="utf-8")
                self.assertIn(first_action, entry)
                before = entry.split(first_action, 1)[0]
                self.assertIn("In Claude Code, return only `BLOCKED (unsupported host)`", before)
                self.assertIn("Codex, Antigravity and Grok Build", before)

    def test_skill_frontmatter_and_version(self):
        skill = self.read("SKILL.md")
        self.assertTrue(skill.startswith("---\nname: speckit-ext-manual\n"))
        self.assertIn("Version: 0.2.0-dev", skill)

    def test_only_current_core_references_are_required(self):
        skill = self.read("SKILL.md")
        references = re.findall(r"\]\((references/[^)]+)\)", skill)
        self.assertTrue(references)
        for reference in references:
            self.assertTrue((SKILL_DIR / reference).is_file(), reference)

    def test_requirements_are_exactly_twenty_contiguous_items(self):
        requirements = self.read("references/requirements.md")
        ids = re.findall(r"^\| (FR-\d{3}) \|", requirements, re.MULTILINE)
        self.assertEqual(ids, [f"FR-{i:03d}" for i in range(1, 21)])

    def test_acceptance_matrix_covers_all_requirements(self):
        matrix = self.read("references/acceptance-matrix.md")
        ids = re.findall(r"^\| (FR-\d{3}) \|", matrix, re.MULTILINE)
        self.assertEqual(ids, [f"FR-{i:03d}" for i in range(1, 21)])

    def test_workflow_defines_status_and_verification_levels(self):
        workflow = self.read("references/workflow.md")
        for value in ("IMPLEMENTED", "PARTIAL", "PLANNED", "REMOVED",
                      "运行验证", "代码验证", "待核实"):
            self.assertIn(value, workflow)

    def test_default_output_is_customer_manual_directory(self):
        skill = self.read("SKILL.md")
        readme = self.read("README.md")
        self.assertIn("docs/manuals/", skill)
        self.assertIn("docs/manuals/", readme)
        self.assertIn("_internal/功能现状盘点.md", skill)

    def test_normal_flow_has_no_legacy_delivery_dependencies(self):
        skill = self.read("SKILL.md")
        for obsolete in ("post_test.py", "manual.py test-bind",
                         "delivery_review.py", "workflow_run.py"):
            self.assertNotIn(obsolete, skill)

    def test_readme_explains_legacy_project_artifact_handling(self):
        readme = self.read("README.md")
        self.assertIn(".specify/manual/", readme)
        self.assertIn("不会自动迁移或删除", readme)
        self.assertIn("不安装或触发 Hook", readme)

    def test_legacy_lifecycle_tooling_is_removed_from_skill_package(self):
        self.assertFalse((SKILL_DIR / "scripts").exists())
        self.assertFalse((SKILL_DIR / "assets").exists())
        allowed = {"workflow.md", "requirements.md", "acceptance-matrix.md"}
        actual = {p.name for p in (SKILL_DIR / "references").iterdir()}
        self.assertEqual(actual, allowed)
        self.assertFalse((REPO_ROOT / "extensions/manual").exists())
        self.assertFalse((REPO_ROOT / "skills/speckit-ext-test/references/manual-handoff.md").exists())

    def test_installation_tutorial_uses_the_focused_manual_workflow(self):
        tutorial = (REPO_ROOT / "tutorial.md").read_text(encoding="utf-8")
        section = tutorial.split("## 9. speckit-ext-manual", 1)[1]
        self.assertIn("speckit-ext-manual v0.2.0-dev", tutorial)
        self.assertIn("| speckit-ext-manual |", tutorial)
        self.assertIn("$speckit-ext-manual all", section)
        self.assertIn("20 项", section)
        self.assertNotIn("$speckit-ext-manual init", section)
        self.assertNotIn("extensions/manual/README.md", section)

    def test_test_skill_does_not_auto_invoke_manual_generation(self):
        test_skill = (REPO_ROOT / "skills/speckit-ext-test/SKILL.md").read_text(encoding="utf-8")
        test_readme = (REPO_ROOT / "skills/speckit-ext-test/README.md").read_text(encoding="utf-8")
        self.assertNotIn("post_test.py", test_skill)
        self.assertNotIn("post-test manual handoff", test_skill.lower())
        self.assertIn("never invokes manual generation automatically", test_readme.lower())


if __name__ == "__main__":
    unittest.main()
