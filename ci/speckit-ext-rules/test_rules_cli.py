"""Run python -m unittest discover -s ci/speckit-ext-rules -v from the repository root."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = Path(os.environ.get(
    "RULES_SCRIPT", REPO_ROOT / "skills/speckit-ext-rules/scripts/rules.py"
)).resolve()
GIT = shutil.which("git")
OUT = "docs/业务规则"
CODE = "src/订单 费率.py"
DOC = "docs/policy.md"
SHIPPING = "src/shipping.py"


def rule(key="R1", path=CODE, **kw):
    value = dict(id=key, title="费率 | 订单", scope="订单", when="订单金额 ≥ 100",
                 module="订单优惠", triage={"kind": "verified", "reason": "已核实当前实现分支。"},
                 effect="减 10 元", case="100 元应付 90 元", status="unknown", refs=[path + "#L1"])
    return dict(value, **kw)


def load_tests(loader, tests, pattern):
    # 同时运行被测技能自带的审核用例，避免在发布目录生成字节码。
    folder = SCRIPT.parents[1] / "tests"
    previous = sys.dont_write_bytecode
    try:
        sys.dont_write_bytecode = True
        tests.addTests(loader.discover(str(folder), pattern="test_review.py", top_level_dir=str(folder)))
    finally:
        sys.dont_write_bytecode = previous
    return tests


class RulesCLI(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.root = self.home / "项目 root"
        self.root.mkdir()
        self.out = self.root / OUT
        self.meta = self.out / ".speckit-ext-rules"
        self.report = self.out / "RULES.generated.md"
        self.state = self.meta / "state.json"
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(
            HOME=str(self.home), TMPDIR=str(self.home), TMP=str(self.home), TEMP=str(self.home),
            PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1",
            GIT_CEILING_DIRECTORIES=self.home.as_posix(), GIT_CONFIG_GLOBAL=os.devnull,
            GIT_CONFIG_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0", GIT_ALLOW_PROTOCOL="",
        )
        self.write(CODE, "if total >= 100:\n    total -= 10\n")
        self.write(DOC, "批准规则：满百减十\n")

    def write(self, path, body):
        dest = self.root / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(body, bytes):
            dest.write_bytes(body)
        else:
            dest.write_text(body, encoding="utf-8", newline="\n")
        return dest

    def git(self, *args, rc=0):
        if not GIT:
            self.skipTest("Git unavailable")
        proc = subprocess.run(
            [GIT, "-c", "user.name=CLI Test", "-c", "user.email=qa@example.org",
             "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false", *args],
            cwd=self.root, env=self.env, encoding="utf-8", errors="replace", capture_output=True, timeout=15,
        )
        self.assertEqual(proc.returncode, rc, (args, proc.stderr))
        return proc.stdout.strip()

    def pair(self):
        return tuple((p.read_bytes(), p.stat().st_mtime_ns) if p.is_file() else None
                     for p in (self.report, self.state))

    def cli(self, *args, blocked=False):
        before = self.pair()
        proc = subprocess.run([sys.executable, "-B", str(SCRIPT), *args, "--root", str(self.root)],
                              cwd=self.home, env=self.env, capture_output=True, encoding="utf-8", timeout=20)
        self.assertEqual(proc.returncode, 2 if blocked else 0, (args, proc.stdout, proc.stderr))
        if blocked:
            self.assertIn("BLOCKED:", proc.stderr)
            self.assertNotIn("Traceback", proc.stderr)
            self.assertNotIn("unsupported operand type", proc.stderr)
            self.assertEqual(self.pair(), before, "failed command modified the catalog")
            return proc.stderr
        return json.loads(proc.stdout)

    def draft(self, plan, name="draft.json", **fields):
        data = dict(ticket=plan["ticket"], reviewed=list(plan["files"]))
        self.write(self.meta / name, json.dumps(dict(data, **fields), ensure_ascii=False))
        return name

    def apply(self, plan, *args, blocked=False, **fields):
        return self.cli("apply", "--batch", self.draft(plan, **fields), *args, blocked=blocked)

    def seed(self, *rules):
        before = self.cli("plan")
        self.assertEqual(before["mode"], "full")
        saved = self.apply(before, rules=rules or [rule()])
        self.assertEqual(saved["active"], len(rules) or 1)
        self.assertEqual(self.cli("verify")["work"], 0)
        return self.cli("plan")

    def get(self, key="R1"):
        return self.cli("show", "--id", key)[0]

    def decide(self, plan, text="满百减十", action="approve", blocked=False):
        return self.cli("decide", "--ticket", plan["ticket"], "--id", "R1", "--action", action,
                        "--text", text, "--source", "确认记录 2026-01", blocked=blocked)

    def test_tree_full_idempotent_regenerate_report(self):
        plan = self.cli("plan", "--mode", "incremental")
        self.assertEqual((plan["source"], plan["mode"]), ("tree", "full"))
        self.assertEqual(plan["files"], {DOC: "A", CODE: "A"})
        self.assertFalse(self.out.exists())
        self.seed(rule(refs=[CODE + "#L1-L2"], status="match", expected="满百减十", basis=[DOC + "#L1"]))
        self.assertEqual(self.cli("show"), {"R1": "费率 | 订单"})
        md = self.report.read_text(encoding="utf-8")
        self.assertIn("费率 &#124; 订单", md)
        self.assertIn("%20", md)
        self.assertIn("#L1-L2", md)
        before = self.pair()
        self.assertEqual(self.cli("apply")["result"], "unchanged")
        self.assertEqual(self.pair(), before)
        self.report.unlink()
        self.cli("verify", blocked=True)
        self.cli("apply")
        self.assertEqual(self.report.read_bytes(), before[0][0])
        self.assertEqual(self.pair()[1], before[1])

    def test_explicit_full_requires_all_files_and_refresh(self):
        self.seed()
        plan = self.cli("plan", "--mode", "full")
        self.assertEqual(plan["files"], {CODE: "R", DOC: "R"})
        self.assertEqual(plan["direct"], ["R1"])
        self.apply(plan, "--mode", "full", reviewed=[CODE], rules=[rule()], blocked=True)
        self.apply(plan, "--mode", "full", checked=["R1"], blocked=True)
        before = self.pair()
        self.apply(plan, "--mode", "full", rules=[rule()])
        self.assertEqual(before, self.pair())

    def test_incremental_content_add_delete_and_rename(self):
        self.seed()
        self.write(CODE, "total -= 20\n")
        (self.root / DOC).rename(self.root / "docs/current.md")
        self.cli("verify", blocked=True)
        plan = self.cli("plan")
        self.assertEqual(plan["mode"], "incremental")
        self.assertEqual(plan["files"], {DOC: "D", CODE: "M", "docs/current.md": "A"})
        self.assertEqual(plan["direct"], ["R1"])
        self.apply(plan, checked=["R1"], blocked=True)
        self.apply(plan, rules=[rule(effect="减 20 元")])
        self.assertEqual(self.get()["effect"], "减 20 元")
        self.cli("verify")

    def test_transitive_and_reverse_impact_basis_change(self):
        self.write(SHIPPING, "ship()\n")
        first = rule(status="match", expected="满百减十", basis=[DOC + "#L1"])
        self.seed(first, rule("R2", SHIPPING, related=["R1", "R3"]), rule("R3", SHIPPING))
        self.write(DOC, "批准规则：满百减二十\n")
        p = self.cli("plan")
        self.assertEqual((p["direct"], p["related"]), (["R1"], ["R2", "R3"]))
        revised = dict(first, expected="满百减二十", status="conflict", question="确认优惠金额")
        self.apply(p, rules=[revised], checked=["R2"], blocked=True)
        self.apply(p, rules=[revised], checked=["R2", "R3"])
        self.cli("verify")
        self.assertIn("发现差异", self.report.read_text(encoding="utf-8"))

    def test_pagination_combined_batches_and_duplicate_ids(self):
        self.write(SHIPPING, "ship()\n")
        first = self.cli("plan", "--limit", "1")
        rest = self.cli("plan", "--offset", str(first["next_offset"]))
        self.assertEqual(first["ticket"], rest["ticket"])
        self.assertEqual(len(first["files"]) + len(rest["files"]), 3)
        self.assertIsNone(rest["next_offset"])
        self.apply(first, rules=[rule()], blocked=True)
        extra = self.draft(rest, "draft-2.json", reviewed=["src/"], rules=[rule()])
        self.cli("apply", "--batch", "draft.json", "--batch", extra, blocked=True)
        self.draft(rest, extra, reviewed=["src/"], rules=[rule("R2", SHIPPING)])
        saved = self.cli("apply", "--batch", "draft.json", "--batch", extra)
        self.assertEqual((saved["active"], saved["files_covered"]), (2, 3))
        self.cli("plan", "--offset", "-1", blocked=True)
        self.cli("plan", "--limit", "0", blocked=True)

    def test_stale_ticket_partial_coverage_and_external_paths(self):
        self.seed()
        self.write(SHIPPING, "ship()\n")
        stale = self.cli("plan")
        self.write(SHIPPING, "ship(2)\n")
        self.apply(stale, blocked=True)
        current = self.cli("plan")
        self.assertNotEqual(stale["ticket"], current["ticket"])
        for reviewed in ([], ["../src/"], [CODE], ["src"], ["./src/"]):
            with self.subTest(reviewed=reviewed):
                self.apply(current, reviewed=reviewed, blocked=True)
        self.apply(current, reviewed=["src/"])
        self.cli("verify")

    def test_manual_history_preserved_and_withdrawn(self):
        initial = self.seed()
        self.decide(initial)
        approved = self.get()["decisions"]
        self.assertEqual(approved[0]["text"], "满百减十")
        current = self.cli("plan")
        self.decide(initial, text="满百减二十", blocked=True)
        self.decide(current, blocked=True)
        self.apply(current, rules=[rule(decisions=[])], blocked=True)
        self.apply(current, rules=[rule(status="match", expected="满百减二十", basis=[DOC+"#L1"])], blocked=True)
        self.write(CODE, "total -= 10\n")
        self.decide(current, text="满百减二十", blocked=True)
        self.apply(self.cli("plan"), rules=[rule(status="match")])
        self.assertEqual(self.get()["decisions"], approved)
        self.decide(self.cli("plan"), text="复审", action="withdraw")
        after = self.get()
        self.assertEqual([d["action"] for d in after["decisions"]], ["approve", "withdraw"])
        self.assertEqual(after["status"], "unknown")
        current = self.cli("plan")
        self.decide(current, text="复审", action="withdraw", blocked=True)
        self.apply(current, rules=[rule(status="match")], blocked=True)
        self.cli("verify")

    def test_retirement_keeps_evidence_and_approval(self):
        self.decide(self.seed())
        (self.root / CODE).unlink()
        p = self.cli("plan")
        self.assertEqual(p["files"], {CODE: "D"})
        self.apply(p, rules=[rule()], blocked=True)
        self.apply(p, retire={"R1": "代码已移除"}, blocked=True)
        saved = self.apply(p, retire={"R1": "代码已移除"}, no_rules="仅剩政策文档")
        self.assertEqual(saved["active"], 0)
        old = self.get()
        self.assertEqual(old["retired"], "代码已移除")
        self.assertEqual(old["decisions"][0]["text"], "满百减十")
        self.assertIn(CODE + "#L1", old["refs"])
        self.assertNotIn("](../../src/", self.report.read_text(encoding="utf-8"))
        self.decide(self.cli("plan"), text="新决定", blocked=True)
        self.cli("verify")

    def test_retired_id_requires_explicit_restore(self):
        self.decide(self.seed())
        old = self.get()["decisions"]
        (self.root / CODE).unlink()
        self.apply(self.cli("plan"), retire={"R1": "入口移除"}, no_rules="仅剩政策文档")
        self.write(CODE, "total -= 10\n")
        p = self.cli("plan")
        self.apply(p, rules=[rule(status="match")], blocked=True)
        self.apply(p, rules=[rule(status="match")], restore=["R2"], blocked=True)
        self.apply(p, rules=[rule(status="match")], restore=["R1"])
        refreshed = self.get()
        self.assertNotIn("retired", refreshed)
        self.assertEqual(refreshed["decisions"], old)
        self.cli("verify")

    def test_limits_retained_replaced_and_no_rules_exclusive(self):
        p = self.cli("plan")
        self.apply(p, rules=[rule()], no_rules="无业务", blocked=True)
        self.apply(p, rules=[rule()], limits=["未包含线下"])
        self.write(SHIPPING, "ship()\n")
        self.apply(self.cli("plan"), limits=["未连接线上"])
        md = self.report.read_text(encoding="utf-8")
        self.assertIn("未包含线下", md)
        self.assertIn("未连接线上", md)
        p = self.cli("plan")
        self.apply(p, replace_limits=True, blocked=True)
        self.apply(p, replace_limits=True, limits=["仅复核源码"])
        md = self.report.read_text(encoding="utf-8")
        self.assertIn("仅复核源码", md)
        self.assertNotIn("未包含线下", md)
        self.assertNotIn("未连接线上", md)
        self.cli("verify")

    def test_cross_catalog_artifacts_excluded_manual_doc_preserved(self):
        manual = self.write(self.out / "人工维护.md", "原文\n")
        self.seed()
        other = self.cli("plan", "--out", "custom/rules")
        self.assertEqual(set(other["files"]), {CODE, DOC, OUT + "/人工维护.md"})
        self.assertEqual(manual.read_bytes(), "原文\n".encode())
        custom = self.root / "custom/rules/.speckit-ext-rules"
        self.write(custom / "draft.json", json.dumps(dict(ticket=other["ticket"], reviewed=list(other["files"]),
                                                         rules=[rule(refs=[OUT+"/RULES.generated.md#L1"])])))
        self.cli("apply", "--out", "custom/rules", "--batch", "draft.json", blocked=True)
        self.cli("verify")

    def test_stale_batch_cannot_overwrite_manual_decision(self):
        before = self.seed()
        self.draft(before, rules=[rule(title="旧稿")])
        self.decide(before)
        self.cli("apply", "--batch", "draft.json", blocked=True)
        self.assertEqual(self.get()["decisions"][0]["text"], "满百减十")
        self.assertEqual(self.get()["title"], rule()["title"])
        self.cli("verify")

    def test_initial_empty_and_nonbusiness_inventory(self):
        (self.root / CODE).unlink()
        (self.root / DOC).unlink()
        self.apply(self.cli("plan"), no_rules="无业务", blocked=True)
        self.write("README.md", "空项目\n")
        p = self.cli("plan")
        self.apply(p, blocked=True)
        self.assertEqual(self.apply(p, no_rules="只有说明")["active"], 0)
        self.cli("verify")

    def test_bad_rule_fields_and_evidence(self):
        p = self.cli("plan")
        for invalid in (dict(id="../bad"), dict(when=" "), dict(refs=[]), dict(refs=[CODE+"#L0"]),
                        dict(refs=[CODE+"#L2-L1"]), dict(refs=[CODE+"#L3"]), dict(refs=["../x#L1"]),
                        dict(refs=["missing#L1"]), dict(related=["R1"]), dict(related=["R2"]),
                        dict(status="match"), dict(expected="期望"), dict(basis=[DOC+"#L1"]),
                        dict(status="conflict", expected="期望", basis=[DOC+"#L1"]), dict(surprise=1)):
            with self.subTest(invalid=invalid):
                self.apply(p, rules=[rule(**invalid)], blocked=True)
        self.apply(p, rules=[rule()], extra=123, blocked=True)
        self.write(self.meta / "draft.json", '{"ticket":"bad","ticket":"' + p["ticket"] + '"}')
        self.assertIn("duplicate JSON key", self.cli("apply", "--batch", "draft.json", blocked=True))

    def test_lock_and_manual_file_edits(self):
        self.seed()
        self.write(SHIPPING, "ship(3)\n")
        p = self.cli("plan")
        lock = self.write(self.meta / "writing.lock", "owned")
        self.apply(p, blocked=True)
        self.assertEqual(lock.read_text(), "owned")
        lock.unlink()
        saved = self.report.read_bytes()
        self.write(self.report, saved + b"manual change\n")
        self.cli("plan", blocked=True)
        self.apply(p, blocked=True)
        self.write(self.report, saved)
        state = json.loads(self.state.read_text(encoding="utf-8"))
        state["data"]["rules"]["R1"]["title"] = "edited"
        self.write(self.state, json.dumps(state))
        self.cli("verify", blocked=True)
        self.apply(p, blocked=True)
        self.state.unlink()
        self.cli("plan", blocked=True)

    def test_output_paths_and_batch_names(self):
        for name in (".", "..", "../outside", str(self.root / OUT), ".git/x", "a//b", "a/../b",
                     "a\\b", "./docs", ".env", "x/.speckit-ext-rules", DOC):
            with self.subTest(out=name):
                self.cli("plan", "--out", name, blocked=True)
        for name in ("../draft.json", "state.json", "draft1.txt", "draft/child.json"):
            self.cli("apply", "--batch", name, blocked=True)
        self.out.mkdir(exist_ok=True)
        (self.root / "business-rules").mkdir()
        self.cli("plan", blocked=True)
        self.assertEqual(self.cli("plan", "--out", OUT)["out"], OUT)

    def test_symlink_output_source_and_batch(self):
        outside = self.write(self.home / "outside.txt", "must be unchanged")
        try:
            (self.root / "linked.txt").symlink_to(outside)
        except OSError as exc:
            self.skipTest(str(exc))
        self.out.symlink_to(self.home, target_is_directory=True)
        self.cli("plan", blocked=True)
        self.out.unlink()
        p = self.cli("plan")
        self.assertNotIn("linked.txt", p["files"])
        self.meta.mkdir(parents=True)
        (self.meta / "draft.json").symlink_to(outside)
        self.cli("apply", "--batch", "draft.json", blocked=True)
        self.report.symlink_to(outside)
        self.cli("plan", blocked=True)
        self.assertEqual(outside.read_text(), "must be unchanged")

    def test_inventory_exclusions(self):
        for path in (".env", ".env.production", ".ssh/config", "credentials.json", "private.pem",
                     "node_modules/lib.js", ".venv/pkg.py", "bundle.min.js", "asset.png", "x.pyc"):
            self.write(path, "ignored\n")
        self.write("opaque", b"data\x00more")
        self.write("too-large.txt", b"x" * (8 * 1024 * 1024 + 1))
        p = self.cli("plan")
        self.assertEqual(set(p["files"]), {DOC, CODE})
        self.assertEqual(p["excluded"]["large"], 1)
        self.assertEqual(p["excluded"]["binary-content"], 1)
        self.assertGreaterEqual(p["excluded"]["sensitive"], 5)

    def test_git_inventory_unborn_ignored_tracked_untracked_and_subdir(self):
        self.git("init", "-q")
        self.write(".gitignore", "ignored/\n")
        self.write("ignored/cache", "skip")
        self.write("ignored/tracked.py", "keep")
        self.git("add", "-f", "ignored/tracked.py")
        p = self.cli("plan")
        self.assertEqual((p["source"], p["revision"]), ("git", "unborn"))
        self.assertEqual(set(p["files"]), {CODE, DOC, ".gitignore", "ignored/tracked.py"})
        self.git("add", DOC, CODE, ".gitignore")
        self.git("commit", "-qm", "init")
        self.assertEqual(self.seed()["revision"], self.git("rev-parse", "HEAD"))
        self.write(SHIPPING, "ship()")
        self.assertEqual(self.cli("plan")["files"], {SHIPPING: "A"})
        self.root = self.root / "src"
        self.cli("plan", blocked=True)

    def test_git_staged_and_working_tree_changes(self):
        self.git("init", "-q")
        self.git("add", DOC, CODE)
        self.git("commit", "-qm", "init")
        self.seed()
        original = (self.root / CODE).read_bytes()
        self.write(CODE, "total -= 30\n")
        self.git("add", CODE)
        self.write(CODE, original)
        p = self.cli("plan")
        self.assertEqual(p["files"], {CODE: "M"})
        self.assertEqual(p["direct"], ["R1"])
        self.write(CODE, "total -= 40\n")
        self.apply(p, rules=[rule()], blocked=True)
        self.apply(self.cli("plan"), rules=[rule(effect="减 40 元")])
        self.cli("verify")
        self.git("add", CODE)
        self.assertEqual(self.cli("plan")["files"], {CODE: "M"})

    def test_git_source_switch_and_broken_repository(self):
        self.seed()
        self.git("init", "-q")
        p = self.cli("plan")
        self.assertEqual((p["source"], p["mode"]), ("git", "full"))
        self.assertEqual(p["direct"], ["R1"])
        self.cli("verify", blocked=True)
        self.apply(p, rules=[rule()])
        self.cli("verify")
        (self.root / ".git").rename(self.home / "previous-git")
        self.write(".git", "gitdir: missing\n")
        self.cli("plan", blocked=True)

    def test_unmerged_git_is_blocked(self):
        self.git("init", "-q", "-b", "main")
        self.git("add", CODE, DOC)
        self.git("commit", "-qm", "init")
        self.git("checkout", "-qb", "feature")
        self.write(CODE, "total -= 30\n")
        self.git("commit", "-qam", "feature")
        self.git("checkout", "-q", "main")
        self.write(CODE, "total -= 40\n")
        self.git("commit", "-qam", "main")
        self.git("merge", "--no-edit", "feature", rc=1)
        self.cli("plan", blocked=True)

    def test_patch_preserve_human(self):
        self.decide(self.seed())
        initial = self.get()
        self.write(CODE, "if total >= 100:\n    total -= 20\n")
        p = self.cli("plan")
        self.apply(p, patches={"R1": dict(
            status="conflict", effect="满百减二十", question="金额有差异",
            case="满100实付80，批准口径实付90", refs=[CODE + "#L1-L2"],
        )})
        now = self.get()
        self.assertEqual(now["decisions"], initial["decisions"])
        self.assertEqual(now["title"], initial["title"])
        self.assertEqual(now["status"], "conflict")
        self.cli("verify")
        self.apply(self.cli("plan"), patches={"R1": dict(status="unknown", question=None)})
        self.assertNotIn("question", self.get())

    def test_patch_reject_unsafe_actions(self):
        p = self.seed()
        for payload in [
            {"R1": {}},
            {"R1": dict(status="unknown", decisions=[])},
            {"R1": dict(status="unknown", id="R2")},
            {"R2": dict(status="unknown")},
            {"R1": dict(status="unknown", case=None)},
            {"R1": dict(status="unknown", refs=[CODE + "#L400"])},
        ]:
            with self.subTest(payload=payload):
                self.apply(p, patches=payload, blocked=True)
        self.apply(p, patches={"R1": dict(status="unknown")}, rules=[rule()], blocked=True)
        self.apply(self.cli("plan", "--mode", "full"), "--mode", "full",
                   patches={"R1": dict(status="unknown")}, blocked=True)

    def test_direct_update_indirect_check(self):
        self.write(SHIPPING, "free_shipping = total >= 100\n")
        shipping = rule("R2", SHIPPING, related=["R1"], title="免邮", effect="免运费", case="满 100 元免邮")
        self.seed(rule(), shipping)
        self.write(CODE, "if total >= 100:\n    total -= 10\n# comment\n")
        initial = self.report.read_bytes()
        p = self.cli("plan")
        self.assertEqual((p["direct"], p["related"]), (["R1"], ["R2"]))
        self.apply(p, patches={"R1": dict(status="unknown")}, checked=["R2"])
        self.assertEqual(self.report.read_bytes(), initial)
        self.cli("verify")

    def test_full_large_pages_single_new_file(self):
        for i in range(1001):
            self.write(f"misc/f{i}.txt", "generated example\n")
        p = self.cli("plan")
        self.assertEqual(p["inventory"], 1003)
        self.assertEqual(p["next_offset"], 100)
        self.apply(p, rules=[rule()], reviewed=[DOC, CODE, "misc/"])
        self.write("misc/delta.txt", "only new source\n")
        self.assertEqual(self.cli("plan")["files"], {"misc/delta.txt": "A"})
        self.apply(self.cli("plan"))
        self.cli("verify")

    def test_document_or_test_alone_cannot_establish_implementation(self):
        samples = {
            DOC: "旧规则规定满百减十\n",
            "tests/test_fee.py": "def test_discount(): assert fee(100) == 90\n",
            "src/test/java/OrderTest.java": "class OrderTest { void check() { assert fee(100) == 90; } }\n",
            "specs/001-order/spec.md": "# 满百减十\n",
        }
        for path, body in samples.items():
            self.write(path, body)
        for path in samples:
            with self.subTest(path=path):
                plan = self.cli("plan", "--mode", "full")
                self.assertIn(path, plan["files"])
                self.apply(plan, "--mode", "full", rules=[rule(path=path)], blocked=True)

    def test_sql_java_and_mybatis_are_implementation_evidence(self):
        samples = {
            "sql/fee.sql": "SELECT CASE WHEN total >= 100 THEN total - 10 ELSE total END FROM orders;\n",
            "src/main/java/Contest.java": "class Contest { int fee(int n) { return n >= 100 ? n - 10 : n; } }\n",
            "src/main/resources/OrderMapper.xml": (
                '<mapper namespace="OrderMapper"><select id="fee" resultType="int">'
                'SELECT CASE WHEN total >= 100 THEN total - 10 ELSE total END FROM orders</select></mapper>\n'
            ),
        }
        for path, body in samples.items():
            self.write(path, body)
        rules = [rule(f"R{i}", path) for i, path in enumerate(samples, 1)]
        self.seed(*rules)
        for item in rules:
            self.assertEqual(self.get(item["id"])["refs"], item["refs"])

    def test_removed_policy_automatically_archives_stale_basis(self):
        initial = rule(status="match", expected="满百减十", basis=[DOC + "#L1"])
        self.seed(initial)
        (self.root / DOC).unlink()
        plan = self.cli("plan")
        self.assertEqual(plan["mode"], "incremental")
        self.apply(plan, patches={"R1": dict(status="unknown")})
        current = self.get()
        self.assertEqual(current["status"], "unknown")
        self.assertNotIn("expected", current)
        self.assertNotIn("basis", current)
        self.assertEqual(current["refs"], initial["refs"])
        self.assertEqual(current["effect"], initial["effect"])
        self.assertEqual(current["past_basis"], [{"expected": initial["expected"], "basis": initial["basis"]}])
        self.cli("verify")

    def test_removed_policy_keeps_current_implementation(self):
        initial = rule(status="match", expected="满百减十", basis=[DOC + "#L1"])
        self.seed(initial)
        (self.root / DOC).unlink()
        plan = self.cli("plan")
        self.assertEqual(plan["mode"], "incremental")
        self.assertEqual(plan["files"], {DOC: "D"})
        self.apply(plan, patches={"R1": dict(status="unknown", expected=None, basis=None)})
        current = self.get()
        self.assertEqual(current["status"], "unknown")
        self.assertNotIn("expected", current)
        self.assertNotIn("basis", current)
        self.assertEqual(current["refs"], initial["refs"])
        self.assertEqual(current["effect"], initial["effect"])
        self.cli("verify")


    def test_project_entry_and_no_repeated_edits(self):
        guide = self.root / "AGENTS.md"
        plan = self.cli("plan")
        self.assertFalse(guide.exists())
        self.apply(plan, rules=[rule(path=DOC)], blocked=True)
        self.assertFalse(guide.exists())
        saved = self.apply(plan, rules=[rule()])
        self.assertEqual(saved["link"], {"status": "added", "file": "AGENTS.md"})
        original = guide.read_bytes(), guide.stat().st_mtime_ns
        text = guide.read_text(encoding="utf-8")
        for part in (OUT + "/RULES.generated.md", "普通开发", "Spec Kit", "源码路径", "编号", "只读"):
            self.assertIn(part, text)
        self.assertEqual(self.cli("verify")["work"], 0)
        self.assertEqual(self.cli("apply")["link"]["status"], "linked")
        self.assertEqual((guide.read_bytes(), guide.stat().st_mtime_ns), original)

    def test_preserve_speckit_markers_bom_crlf_and_detect_manual_edits(self):
        old = "\ufeff# 项目\r\n<!-- SPECKIT START -->\r\n需求 1\r\n<!-- SPECKIT END -->\r\n".encode()
        guide = self.write("AGENTS.md", old)
        self.seed()
        current = guide.read_bytes()
        self.assertTrue(current.startswith(old))
        self.assertNotIn(b"\n", current.replace(b"\r\n", b""))
        self.assertEqual(current.count(b"<!-- SPECKIT START -->"), 1)
        self.assertEqual(current.count(b"<!-- speckit-ext-rules:start -->"), 1)
        self.write("AGENTS.md", current.replace(b" 1", b" 2"))
        self.assertEqual(self.cli("plan")["files"], {"AGENTS.md": "M"})

    def test_nonempty_override_wins_and_custom_path_works(self):
        main = self.write("AGENTS.md", "keep\n")
        alt = self.write("AGENTS.override.md", "use this\n")
        custom = "业务资料/费率 库"
        self.out = self.root / custom
        self.meta = self.out / ".speckit-ext-rules"
        self.state, self.report = self.meta / "state.json", self.out / "RULES.generated.md"
        plan = self.cli("plan", "--out", custom)
        res = self.apply(plan, "--out", custom, rules=[rule()])
        self.assertEqual(res["link"]["file"], alt.name)
        self.assertEqual(main.read_bytes(), b"keep\n")
        self.assertIn(custom + "/RULES.generated.md", alt.read_text(encoding="utf-8"))
        self.cli("verify", "--out", custom)

    def test_no_link_then_attach_on_unchanged_catalog(self):
        guide = self.root / "AGENTS.md"
        self.apply(self.cli("plan"), "--no-link", rules=[rule()])
        self.assertFalse(guide.exists())
        before = self.pair()
        self.cli("verify")
        self.cli("show")
        self.assertFalse(guide.exists())
        self.assertEqual(self.cli("apply")["link"]["status"], "added")
        self.assertEqual(self.pair(), before)
        self.cli("verify")

    def test_conflicting_markers_preserved(self):
        text = "手动保留\n<!-- speckit-ext-rules:start -->\n"
        guide = self.write("AGENTS.md", text)
        self.seed()
        self.assertEqual(self.cli("apply")["link"]["status"], "blocked")
        self.assertEqual(guide.read_bytes(), text.encode())

    def test_link_size_limit(self):
        guide = self.write("AGENTS.md", b"x" * 32768)
        res = self.apply(self.cli("plan"), rules=[rule()])
        self.assertEqual(res["link"]["status"], "blocked")
        self.assertEqual(guide.read_bytes(), b"x" * 32768)
        self.cli("verify")

    def test_link_preserves_external_symlink_target(self):
        outside = self.write(self.home / "guide.md", "keep\n")
        try:
            (self.root / "AGENTS.md").symlink_to(outside)
        except OSError as exc:
            self.skipTest(str(exc))
        res = self.apply(self.cli("plan"), rules=[rule()])
        self.assertEqual(res["link"]["status"], "blocked")
        self.assertEqual(outside.read_bytes(), b"keep\n")

    def test_code_fact_precedes_historical_reference(self):
        self.write(DOC, "旧规则：满百减二十\n")
        self.seed(rule(status="conflict", expected="减 20 元", basis=[DOC + "#L1"],
                       question="本次减免如何调整？"))
        text = self.report.read_text(encoding="utf-8")
        self.assertLess(text.index("实现行为"), text.index("参考口径"))
        self.assertIn("减 10 元", text)
        self.assertIn("减 20 元", text)
        self.assertIn("发现差异", text)
        self.assertIn("仅供对照", text)


if __name__ == "__main__":
    unittest.main()
