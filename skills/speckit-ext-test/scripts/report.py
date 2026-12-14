#!/usr/bin/env python3
"""Invoke the original gate or project existing evidence; never decide acceptance independently."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
import xml.etree.ElementTree as ET

import verify
from design_docs import cell, table, run_directory

LIMIT = 40
MARK = re.compile(rb"(?i)\b(error|exception|fail(?:ed|ure)?|timeout|fatal|traceback|panic|warn(?:ing)?)\b")


def log_index(path, limit=LIMIT):
    """Line offsets only; bounded output, raw evidence remains untouched."""
    hits, count, line, offset, continuation, matched = [], 0, 1, 0, False, False
    with path.open("rb") as stream:
        while True:
            chunk = stream.readline(65536)
            if not chunk:
                break
            if not continuation:
                start = offset
                matched = False
                carry = b""
            if not matched and MARK.search(carry + chunk):
                count += 1
                matched = True
                if len(hits) < limit:
                    hits.append({"line": line, "byte_offset": start})
            offset += len(chunk)
            continuation = not chunk.endswith(b"\n")
            carry = chunk[-32:]
            if not continuation:
                line += 1
    return {"matching_lines": count, "locations": hits, "omitted_matches": count-len(hits),
            "bytes": offset, "note": "Heuristic index, not a completeness or success check. Inspect original log on uncertainty."}


def same_gate(a,b):
    return {k:v for k,v in a.items() if k!="evaluated_at"} == {k:v for k,v in b.items() if k!="evaluated_at"}


def verified_gate(root,run):
    plan = verify.read(run / "plan.json")
    jobs = verify.plan_jobs(plan,run,root)
    seal = verify.frozen(root,run)
    original = verify.read(run / "gate.json")
    actual = verify.gate(root,run,plan,jobs,seal)
    verify.frozen(root,run)
    if not same_gate(original,actual):
        raise ValueError("recorded gate or evidence differs from current re-evaluation")
    return plan,jobs,seal,original


def case_results(run,plan,jobs,gate):
    cases = {}
    for key,job in jobs.items():
        if not job.get("junit"):
            continue
        record = verify.safe(run,key+".result.json")
        try:
            if verify.digest(record) != gate["input_hashes"].get(record.name):
                continue
            r = verify.read(record)
            if (r.get("job") != key or r.get("plan_sha256") != gate["plan_sha256"]
                    or r.get("snapshot") != gate["snapshot"] or r.get("source_unchanged") is not True):
                continue
            p = verify.safe(run,job["junit"])
            if verify.digest(p) != r["artifacts"].get(p.name):
                continue
            cases[key] = verify.parse_junit(p)
        except (OSError, ValueError, KeyError, TypeError, ET.ParseError):
            continue
    return cases


def compact(plan,gate,run):
    jobs = gate["job_statuses"]
    nonpass = [{"id":k,"status":v} for k,v in jobs.items() if v!="PASS"]
    browser = [{"id":x["id"],"status":x["status"]} for x in gate["browser_cases"] if x["status"]!="PASS"]
    metrics = [{"name":k,"actual":v["actual"],"minimum":v["minimum"]} for k,v in gate["metrics"].items() if v["actual"]<v["minimum"]]
    # No raw log text, command args, URLs, environment values or failure messages in default stdout.
    def page(rows):
        return {"items":rows[:LIMIT],"total":len(rows),"omitted":max(0,len(rows)-LIMIT)}
    return {"status":gate["status"],"run_id":run.name,"snapshot":gate["snapshot"],
            "counts":gate["counts"],"test_design":gate["test_design"],"nonpassing_jobs":page(nonpass),
            "nonpassing_browser":page(browser),"failed_metrics":page(metrics),
            "failure_count":len(gate["failures"]),"blocked_count":len(gate["blocked"]),
            "full_gate":"gate.json","local_report":"report.generated.md",
            "note":"Summary only. Review full gate, native artifacts and semantic evidence; no new acceptance decision."}


def render(run,plan,jobs,gate,matrix):
    native = case_results(run,plan,jobs,gate)
    sources = {s["id"]:s for s in matrix["sources"]}
    cases = {x["id"]:x for x in matrix["cases"]}
    b = gate["browser_cases"]
    output = ["# 规格驱动验证报告（程序生成的本地证据投影）",
        "门禁："+gate["status"],"目标："+cell(plan["target"]),"基线："+cell(plan["baseline"]),
        "环境："+cell(plan["environment"]),"快照："+cell(json.dumps(gate["snapshot"],ensure_ascii=False)),
        "## 业务浏览器结果",
        table(["类型","功能","操作","预期","实际证据结果","判定","证据"],
            [(x["category"],x["title"],x["steps"],x["expected"],x["actual"],x["status"],x["trace"]+" / "+x["screenshot"]) for x in b]),
        "## 全部冻结用例（含非浏览器）",
        table(["ID","功能","操作","预期","断言","原生结果","任务门禁","证据"],
            [(x["id"],x["title"],x["steps"],x["expected"],x["assertion"],native.get(x["job"],{}).get(x["case"],"UNKNOWN"),
              gate["job_statuses"].get(x["job"],"BLOCKED"),jobs[x["job"]].get("junit","")) for x in cases.values()]),
        "## 验收汇总",
        table(["指标","通过","总数"],[(k,v["passed"],v["total"]) for k,v in gate["counts"].items()]),
        table(["指标","实际","门槛"],[(k,v["actual"],v["minimum"]) for k,v in gate["metrics"].items()]),
        "## 设计统计\n\n"+cell(json.dumps(gate["test_design"],ensure_ascii=False)),
        "设计文件：test-case-review.md / test-plan.md / test-matrix.json / test-plan-review.md",
        "## 需求追踪",
        table(["类型","义务","依据","用例","门禁覆盖"],[
            (x["group"],x["id"],"; ".join(sources[i]["path"]+" / "+sources[i]["locator"] for i in x["source_ids"]),
             ", ".join(x["case_ids"]),"PASS" if all(gate["job_statuses"].get(cases[i]["job"])=="PASS" and
                 native.get(cases[i]["job"],{}).get(cases[i]["case"])=="PASS" for i in x["case_ids"]) else "NOT_PASSED")
            for x in matrix["coverage"]]),
        "## 实际执行",
        "完整 argv、工作目录、适用性和预定证据参见 plan.json。原始日志及报告保持本地。",
        table(["任务","状态","开始","结束","退出码","原始日志","其他证据"],[
            job_row(run,key,job,gate) for key,job in jobs.items()]),
        "## 失败与阻塞（完整清单）",
        *["- FAIL: "+cell(x) for x in gate["failures"]],
        *["- BLOCKED: "+cell(x) for x in gate["blocked"]],
        "## 待语义审查与补充",
        "实际业务值、UI/API/DB及外部模拟边界、浏览器模式、环境身份、未覆盖范围、缺陷复现与风险、独立审查发现、清理结果须由 Agent 根据本轮真实证据核实补充。程序未推断这些事实。生成文件不得直接分享；先审查敏感内容。PASS 仅为原始门禁所覆盖的快照与范围，不是新验收或上线授权。"]
    return "\n\n".join(output)+"\n"


def job_row(run,key,job,gate):
    p = verify.safe(run,key+".result.json")
    try:
        if verify.digest(p)!=gate["input_hashes"].get(p.name):
            raise ValueError("record not verified")
        row=verify.read(p)
        return (key,gate["job_statuses"][key],row["started"],row["finished"],row["exit_code"],key+".log",
                ", ".join(sorted(row["artifacts"])))
    except (OSError,ValueError,KeyError,TypeError):
        return (key,gate["job_statuses"].get(key,"BLOCKED"),"UNKNOWN","UNKNOWN","UNKNOWN",key+".log（如存在）","UNKNOWN")


def capture_gate(root, run):
    """Invoke unchanged verify.py gate; full stdout/stderr stays in a local log."""
    gate_path = run / "gate.json"
    log_path = run / "gate-command.log"
    if gate_path.exists() or gate_path.is_symlink() or log_path.exists() or log_path.is_symlink():
        raise ValueError("gate already recorded or attempted; preserve original evidence")
    with log_path.open("xb") as stream:
        process = subprocess.run([sys.executable, str(Path(verify.__file__).resolve()), "gate",
                                  "--root", str(root), "--run-id", run.name],
                                 stdin=subprocess.DEVNULL, stdout=stream,
                                 stderr=subprocess.STDOUT, check=False)
    if not gate_path.is_file():
        return {"status":"BLOCKED","run_id":run.name,"gate_exit_code":process.returncode,
                "command_log":log_path.name,"note":"Original gate did not produce a record. Inspect local log."}, 2
    plan,jobs,seal,gate = verified_gate(root,run)
    code = {"PASS":0,"FAIL":1,"BLOCKED":2}[gate["status"]]
    if process.returncode != code:
        raise ValueError("original gate exit code and result differ")
    value=compact(plan,gate,run)
    value.update(command_log=log_path.name,gate_exit_code=code,
                 local_report_exists=(run/"report.generated.md").is_file())
    return value,code


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("gate","summary","render","log-index"))
    parser.add_argument("--root",default=".")
    parser.add_argument("--run-id",required=True)
    parser.add_argument("--job")
    args=parser.parse_args()
    try:
        root=Path(args.root).resolve()
        run=run_directory(root,args.run_id)
        if args.action=="gate":
            value,code=capture_gate(root,run)
            print(json.dumps(value,ensure_ascii=False))
            return code
        if args.action=="log-index":
            key=verify.ident(args.job)
            plan=verify.read(run/"plan.json")
            if key not in {j["id"] for j in plan["jobs"]}:
                raise ValueError("unplanned job")
            # Can diagnose a failed or unfinished run without declaring its evidence verified.
            value=log_index(verify.safe(run,key+".log"))
            value.update(job=key,status="DIAGNOSTIC_ONLY",source=key+".log")
            print(json.dumps(value,ensure_ascii=False))
            return 0
        plan,jobs,seal,gate=verified_gate(root,run)
        gate_hash=verify.digest(run/"gate.json")
        value=compact(plan,gate,run)
        if args.action=="render":
            matrix=verify.read(run/"test-matrix.json")
            document=render(run,plan,jobs,gate,matrix)
            verify.frozen(root,run)
            if not same_gate(gate,verify.gate(root,run,plan,jobs,seal)):
                raise ValueError("evidence changed during report preparation")
            verify.frozen(root,run)
            if gate_hash!=verify.digest(run/"gate.json") or verify.read(run/"gate.json")!=gate:
                raise ValueError("recorded gate changed during report preparation")
            with (run/"report.generated.md").open("x",encoding="utf-8") as f:
                f.write(document)
        else:
            # Summary does not claim the report already exists.
            value["local_report_exists"]=(run/"report.generated.md").is_file()
        print(json.dumps(value,ensure_ascii=False))
        return {"PASS":0,"FAIL":1,"BLOCKED":2}[gate["status"]]
    except (OSError,ValueError,KeyError,TypeError,AttributeError,ET.ParseError,subprocess.SubprocessError) as exc:
        # Avoid echoing arbitrary file contents/URLs from errors on this compact path.
        print(json.dumps({"status":"BLOCKED","error_type":type(exc).__name__,
                          "note":"Report unavailable: verify current freeze, gate and evidence; inspect locally. No acceptance decision generated."}),file=sys.stderr)
        return 2


if __name__=="__main__":
    sys.exit(main())
