#!/usr/bin/env python3
"""Invoke the original gate or project existing evidence; never decide acceptance independently."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import subprocess
import sqlite3
import sys
import xml.etree.ElementTree as ET

import verify
import business_checks
import reconcile as r
from design_docs import cell, table, run_directory

LIMIT = 40
MARK = re.compile(rb"(?i)\b(error|exception|fail(?:ed|ure)?|timeout|fatal|traceback|panic|warn(?:ing)?)\b")
UNSAFE_DETAIL = re.compile(r"(?:https?://\S+|[A-Za-z]:\\[^\s'\"]+|[A-Za-z0-9_\-]{24,})")


def _safe_detail(exc):
    if isinstance(exc, json.JSONDecodeError):
        return "invalid JSON"
    if not isinstance(exc, ValueError):
        return ""
    text = " ".join(str(exc).split())
    text = UNSAFE_DETAIL.sub("[redacted]", text)
    return text[:160]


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


def outcome_issues(checks):
    # Only field labels, with a fixed preview budget. The local report retains every issue.
    issues = [c for c in checks if c["status"] != "PASS"]
    rows = []
    for check in issues[:8]:
        fields = check.get("fields", []) + check.get("missing", [])
        rows.append({"id":check["case_id"], "status":check["status"], "artifact":check["artifact"],
                     "reason":check["reason"], "groups":len(fields),
                     "labels":[[label[:48] for label in g[:3]] for g in fields[:2]]})
    return {"checked":len(checks), "items":rows, "total":len(issues), "omitted":len(issues)-len(rows)}


def decision(gate):
    # Never delegate verdicts to a summarizer. Project the original gate exactly.
    result = gate["status"]
    if result not in ("PASS", "FAIL", "BLOCKED"):
        raise ValueError("missing gate decision")
    checks = gate.get("business_checks", [])
    issues = outcome_issues(checks)
    if result == "PASS" and (issues["total"] or gate["failures"] or gate["blocked"]):
        raise ValueError("inconsistent gate verdict")
    if result != "FAIL" and any(c["status"] == "FAIL" for c in checks):
        raise ValueError("business failure missing from verdict")
    return {"status":result, "business_issues":issues}


def observation_counts(rows):
    """Each selected matrix case contributes once, irrespective of its job verdict."""
    def counts(key, labels):
        values = Counter(row[key] for row in rows)
        return {name:values[label] for label,name in labels.items()}
    labels = {"PASS":"passed", "FAIL":"failed", "SKIPPED":"skipped", "UNKNOWN":"unknown"}
    return {"total":len(rows), "native":counts("native", labels),
            "observed":counts("observed", dict(labels, BLOCKED="blocked")),
            "business_checks":counts("business", {"MATCHED":"matched", "MISMATCHED":"mismatched",
                                                  "UNVERIFIED":"unverified", "UNCONFIGURED":"unconfigured"})}


def case_observations(run,plan,jobs,gate,matrix):
    """Project verified evidence only. Never promote observations to a gate verdict."""
    native = case_results(run,plan,jobs,gate)
    browser = {(x["job"], x["case"]): x["status"] for x in gate["browser_cases"]}
    required = {(x["job"], x["case"]) for x in plan.get("browser", {}).get("cases", [])
                if plan["browser"].get("required")}
    bound = {case["id"] for group in business_checks.bindings(matrix,jobs).values() for case in group}
    checks = {x["case_id"]:x["status"] for x in gate.get("business_checks", [])}
    rows = {}
    for case in matrix["cases"]:
        key, job, name = case["id"], case["job"], case["case"]
        status = native.get(job, {}).get(name, "UNKNOWN")
        if name.startswith("[suite]::"):
            status = "UNKNOWN"
        pair = (job, name)
        ui = browser.get(pair, "BLOCKED" if pair in required else "N/A")
        observed = status
        if status == "PASS" and ui not in ("PASS", "N/A"):
            observed = "FAIL" if ui == "FAIL" else "BLOCKED"
        business = "UNCONFIGURED"
        if key in bound:
            business = {"PASS":"MATCHED", "FAIL":"MISMATCHED"}.get(checks.get(key), "UNVERIFIED")
        rows[key] = {"native":status, "browser":ui, "observed":observed, "business":business,
                     "job_status":gate["job_statuses"].get(job, "BLOCKED")}
    totals = observation_counts(rows.values())
    groups = ("requirements", "scenarios", "regressions")
    totals["gate_obligations"] = {k:sum(gate["counts"].get(g, {}).get(k, 0) for g in groups)
                                  for k in ("passed", "total")}
    return {"rows":rows, "totals":totals}


def compact(plan,gate,run,observations=None):
    jobs = gate["job_statuses"]
    nonpass = [{"id":k,"status":v} for k,v in jobs.items() if v!="PASS"]
    browser = [{"id":x["id"],"status":x["status"]} for x in gate["browser_cases"] if x["status"]!="PASS"]
    metrics = [{"name":k,"actual":v["actual"],"minimum":v["minimum"]} for k,v in gate["metrics"].items() if v["actual"]<v["minimum"]]
    # No raw log text, command args, URLs, environment values or failure messages in default stdout.
    def page(rows):
        return {"items":rows[:LIMIT],"total":len(rows),"omitted":max(0,len(rows)-LIMIT)}
    return {**decision(gate),"run_id":run.name,"snapshot":gate["snapshot"],
            **({"case_observations":observations["totals"]} if observations is not None else {}),
            "counts":gate["counts"],"test_design":gate["test_design"],"runtime_identity":gate.get("runtime_identity","NOT_BOUND"),"nonpassing_jobs":page(nonpass),
            "nonpassing_browser":page(browser),"failed_metrics":page(metrics),
            "failure_count":len(gate["failures"]),"blocked_count":len(gate["blocked"]),
            "full_gate":"gate.json","local_report":"report.generated.md",
            "note":"Summary only. Review full gate, native artifacts and semantic evidence; no new acceptance decision."}


def render(run,plan,jobs,gate,matrix,observations=None):
    if observations is None:
        observations = case_observations(run,plan,jobs,gate,matrix)
    rows, totals = observations["rows"], observations["totals"]
    sources = {s["id"]:s for s in matrix["sources"]}
    b = gate["browser_cases"]
    def measurements(counts):
        n = counts["observed"]
        return (f'{n["passed"]}/{counts["total"]} 通过，失败 {n["failed"]}，'
                f'跳过 {n["skipped"]}，阻塞 {n["blocked"]}，未知 {n["unknown"]}')
    def fields(counts):
        n = counts["business_checks"]
        return (f'匹配 {n["matched"]}，不符 {n["mismatched"]}，'
                f'未核实 {n["unverified"]}，未配置 {n["unconfigured"]}')
    def obligation(row):
        selected = [rows[i] for i in row["case_ids"]]
        counts = observation_counts(selected)
        jobs_seen = ", ".join(sorted({x["job_status"] for x in selected}))
        # Per-obligation coverage includes required browser evidence as well as the job.
        passed = all(x["job_status"] == x["observed"] == "PASS" for x in selected)
        basis = "; ".join(sources[i]["path"]+" / "+sources[i]["locator"] for i in row["source_ids"])
        return (row["group"], row["id"], basis, ", ".join(row["case_ids"]), measurements(counts),
                fields(counts), jobs_seen, "PASS" if passed else "NOT_PASSED")
    coverage = totals["gate_obligations"]
    output = ["# 规格驱动验证报告（程序生成的本地证据投影）",
        "门禁："+decision(gate)["status"],"目标："+cell(plan["target"]),"基线："+cell(plan["baseline"]),
        "环境："+cell(plan["environment"]),"快照："+cell(json.dumps(gate["snapshot"],ensure_ascii=False)),
        "## 用例实测与原门禁",
        "冻结用例实测（JUnit 和适用的浏览器证据）："+measurements(totals)+"。",
        "专用字段核对："+fields(totals)+"。",
        f'原门禁验收项：{coverage["passed"]}/{coverage["total"]} 通过（需求、场景、回归）。'
        "同一用例可关联多个验收项，总计只算一次。逐项覆盖还要求所属任务和适用的浏览器证据通过，浏览器在原门禁中单独计数。",
        "## 业务浏览器结果",
        table(["类型","功能","操作","预期","实际证据结果","判定","证据"],
            [(x["category"],x["title"],x["steps"],x["expected"],x["actual"],x["status"],x["trace"]+" / "+x["screenshot"]) for x in b]),
        "## 全部冻结用例（含非浏览器）",
        table(["ID","功能","操作","预期","断言","原生结果","浏览器","专用字段","任务门禁","证据"],
            [(x["id"],x["title"],x["steps"],x["expected"],x["assertion"],rows[x["id"]]["native"],
              rows[x["id"]]["browser"],rows[x["id"]]["business"],rows[x["id"]]["job_status"],
              jobs[x["job"]].get("junit","")) for x in matrix["cases"]]),
        "## 验收汇总",
        table(["指标","通过","总数"],[(k,v["passed"],v["total"]) for k,v in gate["counts"].items()]),
        table(["指标","实际","门槛"],[(k,v["actual"],v["minimum"]) for k,v in gate["metrics"].items()]),
        "## 设计统计\n\n"+cell(json.dumps(gate["test_design"],ensure_ascii=False)),
        "设计文件：test-case-review.md / test-plan.md / test-matrix.json / test-plan-review.md",
        "## 需求追踪",
        table(["类型","义务","依据","用例","实测结果","专用字段","任务门禁","门禁覆盖"],
              [obligation(x) for x in matrix["coverage"]]),
        "## 实际执行",
        "完整 argv、工作目录、适用性和预定证据参见 plan.json。原始日志及报告保持本地。",
        table(["任务","状态","开始","结束","退出码","原始日志","其他证据"],[
            job_row(run,key,job,gate) for key,job in jobs.items()]),
        "## 失败与阻塞（完整清单）",
        *["- FAIL: "+cell(x) for x in gate["failures"]],
        *["- BLOCKED: "+cell(x) for x in gate["blocked"]],
        *(["## 业务数据核对", table(["用例", "判定", "原因", "差异或缺失字段", "证据"],
           [(x["case_id"], x["status"], x.get("reason", ""),
             json.dumps(x.get("fields", []) + x.get("missing", []), ensure_ascii=False), x["artifact"])
            for x in gate["business_checks"]])] if gate.get("business_checks") else []),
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
    observations=case_observations(run,plan,jobs,gate,verify.read(run/"test-matrix.json"))
    value=compact(plan,gate,run,observations)
    value.update(command_log=log_path.name,gate_exit_code=code,
                 local_report_exists=(run/"report.generated.md").is_file())
    return value,code


def prepare_execution(root,run):
    """Prepare existing, independently reviewed inputs. No launch or approval."""
    import design_docs
    import scope_contract
    r.require(not any((run/x).exists() for x in ("freeze.json","gate.json","execute-command.json")) and
              not any(run.glob("*.result.json")),"prepare requires a fresh run")
    path=r.local_file(run,"plan.json")
    if not path.exists():
        design_docs.assemble(root,run)
    plan=r.read_json(path)
    spec=plan.get("knowledge_binding")
    # Only fill the missing digest of an actual reviewed file, never accept
    # replacement of a previously bound review without a new reviewed plan.
    if spec is not None and not spec.get("review_sha256"):
        scope_contract.bind_plan(root,run)
        plan=r.read_json(path)
    jobs=verify.plan_jobs(plan,run,root)
    verify.assets.binding(root,run,plan)
    import maintain
    maintain.plan_contract(root,run,plan)
    verify.diagnostic.contract(root,run,plan)
    verify.runtime.contract(root,run,plan)
    documents=[r.local_file(run,x) for x in verify.plan_review.FILES if x!="test-matrix.json"]
    if not any(x.exists() for x in documents):
        design_docs.materialize(root,run,plan,r.read_json(r.local_file(run,"test-matrix.json"),10*1024*1024))
    _,_,summary=verify.plan_review.validate(root,run,plan,verify.safe,verify.digest)
    return {"status":"READY_FOR_USER_PLAN_REVIEW","runtime_status":"NOT_RUN",
            "run_id":run.name,"plan_sha256":r.digest(path),"jobs":len(jobs),
            "test_design":summary,"business_plan":"test-plan.md",
            "note":"Show actual business plan and resolve outstanding risks before explicit execution. No startup, freeze, approval or acceptance generated."}


def execute_plan(root,run):
    """Thin explicit orchestration over the same reviewed runner and runtime session."""
    import runtime_session
    plan=r.read_json(r.local_file(run,"plan.json"))
    jobs=verify.plan_jobs(plan,run,root)
    r.require(not any((run/x).exists() for x in ("freeze.json","gate.json","execute-command.json",
              "runtime.pending.json","runtime.session.json","runtime.cleanup.json")) and
              not any(run.glob("*.result.json")),"execution already attempted; create new run")
    # Prevalidate the existing design and binding. Do not assemble, modify,
    # approve or install anything in execution mode.
    verify.plan_review.validate(root,run,plan,verify.safe,verify.digest)
    verify.assets.binding(root,run,plan)
    import maintain
    maintain.plan_contract(root,run,plan)
    verify.diagnostic.contract(root,run,plan)
    bound=verify.runtime.contract(root,run,plan)
    plan_sha=r.digest(run/"plan.json")
    r.require(r.read_json(run/"plan.json")==plan,"plan changed during preflight")
    r.write_new(r.local_file(run,"execute-command.json"),{"schema_version":1,"plan_sha256":plan_sha})
    if bound is not None and any("launch" in c for c in bound["components"]):
        value=runtime_session.session(root,run)
        value["execution_mode"]="managed_foreground"
        # The session invokes original freeze and per-job execution.
        return value,2 if value["status"]=="BLOCKED" else 0
    command=[sys.executable,str(Path(verify.__file__).resolve()),"--root",str(root),"--run-id",run.name]
    def invoke(action,job=None):
        name="execute-"+action+("-"+job if job else "")+".log"
        r.require(r.digest(run/"plan.json")==plan_sha,"plan changed after preflight")
        with r.local_file(run,name).open("xb") as out:
            args=[*command,action]+(["--job",job] if job else [])
            return subprocess.run(args,stdin=subprocess.DEVNULL,stdout=out,stderr=subprocess.STDOUT,check=False).returncode
    if invoke("freeze")!=0:
        return {"status":"BLOCKED","runtime_status":"NOT_RUN","command_log":"execute-freeze.log",
                "note":"Inspect original freeze log; no automatic retry."},2
    codes={}
    for key in jobs:
        code=invoke("run",key)
        codes[key]=code
        if code not in (0,1):
            return {"status":"BLOCKED","job_exit_codes":codes,"not_attempted":sorted(set(jobs)-set(codes)),
                    "command_log":"execute-run-"+key+".log","note":"Original execution blocked; preserve evidence."},2
    # Even exit 0 is not acceptance. A native exit 1 is recorded and the
    # remaining mandatory jobs still run. Final independent review is separate.
    return {"status":"EXECUTED_REVIEW_REQUIRED","execution_mode":"native",
            "job_exit_codes":codes,"not_attempted":[],
            "note":"Inspect actual evidence, perform final independent review, then invoke original gate. No PASS issued."},0


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("prepare","execute","gate","finish","summary","render","log-index"))
    parser.add_argument("--root",default=".")
    parser.add_argument("--run-id",required=True)
    parser.add_argument("--job")
    args=parser.parse_args()
    try:
        root=Path(args.root).resolve()
        run=run_directory(root,args.run_id)
        if args.action=="prepare":
            print(json.dumps(prepare_execution(root,run),ensure_ascii=True))
            return 0
        if args.action=="execute":
            value,code=execute_plan(root,run)
            print(json.dumps(value,ensure_ascii=True))
            return code
        if args.action in ("gate", "finish"):
            value,code=capture_gate(root,run)
            if args.action == "gate" or not (run / "gate.json").is_file():
                print(json.dumps(value,ensure_ascii=True))
                return code
        if args.action=="log-index":
            key=verify.ident(args.job)
            plan=verify.read(run/"plan.json")
            if key not in {j["id"] for j in plan["jobs"]}:
                raise ValueError("unplanned job")
            # Can diagnose a failed or unfinished run without declaring its evidence verified.
            value=log_index(verify.safe(run,key+".log"))
            value.update(job=key,status="DIAGNOSTIC_ONLY",source=key+".log")
            print(json.dumps(value,ensure_ascii=True))
            return 0
        plan,jobs,seal,gate=verified_gate(root,run)
        gate_hash=verify.digest(run/"gate.json")
        matrix=verify.read(run/"test-matrix.json")
        observations=case_observations(run,plan,jobs,gate,matrix)
        value=compact(plan,gate,run,observations)
        if args.action in ("render", "finish"):
            document=render(run,plan,jobs,gate,matrix,observations)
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
        print(json.dumps(value,ensure_ascii=True))
        return {"PASS":0,"FAIL":1,"BLOCKED":2}[gate["status"]]
    except (OSError,ValueError,KeyError,TypeError,AttributeError,ET.ParseError,subprocess.SubprocessError,sqlite3.Error) as exc:
        # Avoid echoing arbitrary file contents/URLs from errors on this compact path.
        payload={"status":"BLOCKED","error_type":type(exc).__name__,
                 "note":"Report unavailable: verify current freeze, gate and evidence; inspect locally. No acceptance decision generated."}
        detail=_safe_detail(exc)
        if detail:
            payload["detail"]=detail
        print(json.dumps(payload,ensure_ascii=True),file=sys.stderr)
        return 2


if __name__=="__main__":
    sys.exit(main())
