#!/usr/bin/env python3
"""Generate design documents from a reviewed matrix; never invent approval."""
import argparse
import json
from pathlib import Path
import sys

import plan_review
import verify


def run_directory(root, run_id):
    # New helpers refuse symlink/junction redirection of the run directory.
    expected = root / verify.RUNS / verify.ident(run_id)
    if expected.resolve() != expected or not expected.is_dir():
        raise ValueError("expected existing direct run directory")
    return expected


def required_text(obj, key):
    value = obj.get(key)
    if not plan_review.text(value):
        raise ValueError("missing explicit design note: " + key)
    return value


def cell(value):
    # Local Markdown only; do not copy raw secrets into any input field.
    return str(value).replace("\\", "\\\\").replace("|", "\\|").replace("<", "&lt;").replace(">", "&gt;").replace("\r", " ").replace("\n", " ")


def table(headers, rows):
    return "\n".join(["| " + " | ".join(map(cell, headers)) + " |",
                      "| " + " | ".join("---" for _ in headers) + " |"] +
                     ["| " + " | ".join(map(cell, row)) + " |" for row in rows])


def derive_mappings(data):
    """Project coverage into native references; validate identities without guessing."""
    cases = plan_review.index(data.get("cases"), "case")
    if not cases:
        raise ValueError("empty cases")
    result = {group: {} for group in plan_review.GROUPS}
    seen = set()
    for case in cases.values():
        pair = plan_review.ref(case)
        if pair in seen:
            raise ValueError("duplicate native case")
        seen.add(pair)
    for row in data["coverage"]:
        group, key = row["group"], row["id"]
        if group not in result or not plan_review.text(key) or key in result[group]:
            raise ValueError("unknown or duplicate obligation")
        ids = plan_review.unique_strings(row["case_ids"], "coverage case IDs")
        if not ids or not ids <= cases.keys():
            raise ValueError("unknown or empty coverage")
        result[group][key] = [{"job": cases[x]["job"], "case": cases[x]["case"]}
                              for x in sorted(ids)]
    return result


def check_mappings(plan, data):
    expected = derive_mappings(data)
    for group in expected:
        actual = plan[group]
        if set(actual) != set(expected[group]):
            raise ValueError("plan differs from matrix: " + group)
        for key, refs in actual.items():
            pairs = [plan_review.ref(x) for x in refs]
            if len(pairs) != len(set(pairs)) or set(pairs) != {plan_review.ref(x) for x in expected[group][key]}:
                raise ValueError("plan differs from matrix: " + group + "/" + key)


def documents(plan, data, approved):
    check_mappings(plan, data)
    notes = data["documentation"]
    sources = plan_review.index(data["sources"], "source")
    candidates = plan_review.index(data["candidates"], "candidate")
    cases = plan_review.index(data["cases"], "case")
    review = data["review"]
    assessments = plan_review.index(notes["candidate_assessments"], "candidate assessment")
    if set(assessments) != set(candidates):
        raise ValueError("every candidate requires explicit assessment")
    for item in assessments.values():
        for field in ("assessment", "before_assertion", "after_assertion"):
            required_text(item, field)
    inventory = table(["来源", "类型", "文件", "定位", "候选数", "无候选理由"],
        [(s["id"], s["kind"], s["path"], s["locator"], s["candidate_count"], s.get("no_candidates_reason", "")) for s in sources.values()])
    dispositions = table(["候选", "来源/定位", "标题", "处置", "依据", "审核", "原断言", "新断言", "义务", "替代用例", "排除类别"],
        [(x["id"], x["source_id"]+" / "+x["locator"], x["title"], x["action"], x["reason"],
          assessments[x["id"]]["assessment"], assessments[x["id"]]["before_assertion"],
          assessments[x["id"]]["after_assertion"],
          ", ".join(y["group"]+"/"+y["id"] for y in x["obligations"]),
          ", ".join(x["case_ids"]), x.get("exclusion_reason","")) for x in candidates.values()])
    coverage = table(["义务类型", "义务", "用例", "来源"],
        [(x["group"], x["id"], ", ".join(x["case_ids"]), ", ".join(x["source_ids"])) for x in data["coverage"]])
    cases_table = table(["用例", "功能", "实际操作", "预期", "断言", "设计依据", "来源", "复用方式", "原生用例"],
        [(x["id"], x["title"], x["steps"], x["expected"], x["assertion"], x["reason"],
          ", ".join(x["source_ids"]), x["origin"], x["job"]+" / "+x["case"]) for x in cases.values()])
    case_doc = "# 测试用例审查\n\n" + inventory + "\n\n" + dispositions + "\n\n" + coverage + "\n"
    plan_doc = ("# 业务测试计划\n\n目标：" + cell(plan["target"]) + "\n\n基线：" + cell(plan["baseline"]) +
        "\n\n环境：" + cell(plan["environment"]) + "\n\n" + "\n\n".join(
            "## " + label + "\n\n" + cell(required_text(notes,key)) for key,label in (
                ("scope","业务范围"),("test_data","测试数据"),("impact","影响及回归范围"),
                ("risks","风险与未知"),("applicability","适用性及排除依据"),
                ("tools","工具及运行准备"),("browser_mode","浏览器模式及原因"))) +
        "\n\n## 业务用例\n\n" + cases_table + "\n\n## 义务映射\n\n" + coverage +
        "\n\n执行命令及证据位置以 plan.json 为准。\n")
    output = {"test-case-review.md": case_doc, "test-plan.md": plan_doc}
    if approved:
        # Review comes from the independent reviewer, never from this renderer.
        if review.get("decision") != "APPROVED" or review.get("open_blockers") != 0:
            raise ValueError("review is not approved")
        findings = notes.get("review_findings")
        if not isinstance(findings,list) or not findings:
            raise ValueError("explicit independent review findings required")
        review_doc = ("# 独立测试计划评审\n\n设计者：" + cell(required_text(review,"designer")) +
            "\n\n评审者：" + cell(required_text(review,"reviewer")) +
            "\n\n来源：" + cell(required_text(review,"provenance")) +
            "\n\n评审范围：" + cell(required_text(notes,"review_scope")) + "\n\n" +
            table(["发现/质疑", "证据/定位", "处理结论"],
                  [(required_text(x,"finding"),required_text(x,"evidence"),required_text(x,"resolution")) for x in findings]) +
            "\n\n" + table(["审核项","结果"],[(k,review.get(k)) for k in plan_review.CHECKS]) +
            "\n\n评审决定：" + cell(review["decision"]) + "\n\n未解决阻塞：" +
            str(review["open_blockers"]) + "\n\n本文件由评审者提供的结构化记录派生，不构成额外独立评审。\n")
        output["test-plan-review.md"] = review_doc
    return output


def materialize(root, run, plan, data):
    if not run.is_dir() or any((run / f).exists() for f in ("freeze.json","gate.json")) or any(run.glob("*.result.json")):
        raise ValueError("materialize requires a fresh, unfrozen run")
    # Existing manual artifacts are supported but never overwritten.
    files = documents(plan, data, approved=True)
    if any((run / name).exists() or (run / name).is_symlink() for name in files):
        raise ValueError("design documents already exist; preserve them")
    verify.plan_jobs(plan, run, root)
    created = []
    try:
        for name, value in files.items():
            p = run / name
            with p.open("x", encoding="utf-8") as f:
                created.append(p)
                f.write(value)
        # All original structural checks still apply. No seal or approval is created here.
        plan_review.validate(root, run, plan, verify.safe, verify.digest)
    except BaseException:
        for p in created:
            p.unlink(missing_ok=True)
        raise
    return list(files)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("mappings","preview","materialize"))
    parser.add_argument("--root", default=".")
    parser.add_argument("--run-id", required=True)
    args = parser.parse_args()
    try:
        root = Path(args.root).resolve()
        run = run_directory(root, args.run_id)
        data = verify.read(run / "test-matrix.json")
        if args.action == "mappings":
            print(json.dumps(derive_mappings(data), ensure_ascii=False, indent=2))
            return 0
        plan = verify.read(run / "plan.json")
        if args.action == "preview":
            docs = documents(plan, data, approved=False)
            print(docs["test-plan.md"])
            counts = {a:sum(x["action"]==a for x in data["candidates"]) for a in sorted(plan_review.ACTIONS)}
            print("候选处置（未验收）：" + json.dumps(counts, ensure_ascii=False))
            return 0
        print(json.dumps({"documents":materialize(root, run, plan, data),"status":"RENDERED_NOT_FROZEN"},ensure_ascii=False))
        return 0
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        print("BLOCKED: " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
