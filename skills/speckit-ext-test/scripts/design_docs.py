#!/usr/bin/env python3
"""Generate design documents from a reviewed matrix; never invent approval."""
import argparse
import json
from pathlib import Path
import sys
import subprocess

import plan_review
import verify
import knowledge as k
import reconcile as r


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
    outcomes = [(x["id"], json.dumps(x["outcome"], ensure_ascii=False))
                for x in cases.values() if "outcome" in x]
    if outcomes:
        plan_doc += "\n## 业务数据核对\n\n" + table(["用例", "核对规则"], outcomes) + "\n"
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


def prior_design(root,origin):
    """Check captured historical evidence without claiming current runtime PASS."""
    plan=r.read_json(r.local_file(origin,"plan.json"))
    seal=r.read_json(r.local_file(origin,"freeze.json"))
    gate=r.read_json(r.local_file(origin,"gate.json"))
    r.require(gate["status"]=="PASS" and not seal.get("diagnostic_binding") and
              gate["snapshot"]==seal["snapshot"] and gate["plan_sha256"]==seal["plan_sha256"]==r.digest(origin/"plan.json") and
              gate["design_sha256"]==seal["design_sha256"] and gate["design_source_sha256"]==seal["design_source_sha256"],
              "prior approved passing design evidence required")
    binding=seal.get("knowledge_binding")
    r.require(binding is not None and gate.get("knowledge_binding")==binding and binding["workspace"]==r.identity(root),
              "prior design requires same-worktree managed knowledge binding")
    for name,sha in {**gate["input_hashes"],**seal["design_sha256"]}.items():
        r.require(r.digest(r.local_file(origin,name))==sha,"prior design/evidence changed")
    for job in plan["jobs"]:
        name=job["id"]+".result.json"
        p=r.local_file(origin,name)
        rec=r.read_json(p)
        r.require(gate["input_hashes"][name]==r.digest(p) and rec["job"]==job["id"] and
                  rec["plan_sha256"]==seal["plan_sha256"] and rec["snapshot"]==seal["snapshot"] and
                  gate["job_statuses"][job["id"]]=="PASS" and rec["exit_code"]==0,
                  "prior native execution identity missing")
        for file,sha in rec["artifacts"].items():
            r.require(r.digest(r.local_file(origin,file))==sha,"prior native artifact changed")
    matrix=r.read_json(r.local_file(origin,"test-matrix.json"),10*1024*1024)
    check_mappings(plan,matrix)
    r.require(matrix["review"]["decision"]=="APPROVED","prior design lacks recorded approval")
    return plan,seal,matrix


def reuse_candidates(root,origin,run,plan=None,target=None):
    """Extract scoped historical design fragments, never approval or a new matrix."""
    r.require(origin!=run and not (run/"freeze.json").exists() and not (run/"gate.json").exists(),
              "reuse requires a distinct unfrozen destination")
    early=plan is None
    if early:
        r.require(not (run/"plan.json").exists() and target is not None,
                  "pre-design reuse requires exact feature and no existing plan")
    else:
        r.require(target is None and r.read_json(r.local_file(run,"plan.json"))==plan,
                  "current plan differs from disk or target ambiguous")
    old,seal,matrix=prior_design(root,origin)
    model=k.validate(root,k.read_catalog(root,k.CATALOG))
    old_binding=seal["knowledge_binding"]
    original_assets=old.get("asset_execution",{})
    if early:
        feature=model["features"].get(target)
        r.require(feature is not None and feature["lifecycle"]!="RETIRED","active exact feature ID required")
        # Before the new plan exists, historical fragments are leads only.
        # Include new assets as explicit gaps. Never invent current mappings.
        assets={aid:original_assets.get(aid) for aid in feature["asset_ids"]
                if model["assets"][aid].get("lifecycle","ACTIVE")=="ACTIVE"}
        current_scope={"requirement_ids":feature["requirements"]}
    else:
        current_scope=plan.get("knowledge_binding")
        r.require(current_scope is not None and current_scope["catalog_sha256"]==r.catalog_hash(root),
                  "current catalog scope must be explicit")
        assets=plan.get("asset_execution",{})
    sources=plan_review.index(matrix["sources"],"source")
    old_cases=plan_review.index(matrix["cases"],"case")
    old_jobs={j["id"]:j for j in old["jobs"]}
    current_jobs=old_jobs if early else {j["id"]:j for j in plan["jobs"]}
    selected={}
    missing=[]
    for aid,entry in sorted(assets.items()):
        if entry is None:
            missing.append({"asset":aid,"reason":"no historical native mapping"});continue
        pair=plan_review.ref(entry)
        a=model["assets"].get(aid)
        old_entry=original_assets.get(aid)
        if (a is None or a.get("lifecycle","ACTIVE")!="ACTIVE" or
                model["asset_states"][aid]=="STALE" or old_entry!=entry or
                entry["path"]!=a["path"] or entry["case"]!=a["native_key"]):
            missing.append({"asset":aid,"reason":"asset mapping or source changed"});continue
        matches=[x for x in old_cases.values() if plan_review.ref(x)==pair]
        if len(matches)!=1:
            missing.append({"asset":aid,"reason":"no unique historical case"});continue
        case=matches[0]
        if (entry["job"] not in current_jobs or not current_jobs[entry["job"]].get("junit") or
                entry["job"] not in old_jobs or not old_jobs[entry["job"]].get("junit") or
                verify.parse_junit(r.local_file(origin,old_jobs[entry["job"]]["junit"])).get(entry["case"])!="PASS"):
            missing.append({"asset":aid,"reason":"native case evidence missing"});continue
        old_obligations={(x["group"],x["id"]) for x in matrix["coverage"] if case["id"] in x["case_ids"]}
        current_obligations=None if early else {(g,q) for g in plan_review.GROUPS for q,refs in plan[g].items()
                             if pair in {plan_review.ref(x) for x in refs}}
        if (not early and old_obligations!=current_obligations) or not set(a["requirement_ids"])<=set(current_scope["requirement_ids"]):
            missing.append({"asset":aid,"reason":"business obligation mapping changed"});continue
        basis=set(case["source_ids"])
        for row in matrix["coverage"]:
            if case["id"] in row["case_ids"]:
                basis.update(row["source_ids"])
        candidates=[x for x in matrix["candidates"] if case["id"] in x["case_ids"]]
        basis.update(x["source_id"] for x in candidates)
        refs=set(a["assertion_refs"]+a["driver_refs"]+[a["review_ref"]])
        for fid in a["feature_ids"]:
            f=model["features"][fid]
            refs.update(f["source_refs"]+[f["review_ref"]])
        for qid in a["requirement_ids"]:
            q=model["requirements"][qid]
            refs.update(q["source_refs"]+[q["approval_ref"],q["review_ref"]])
        try:
            for sid in basis:
                path=sources[sid]["path"]
                r.require(seal["design_source_sha256"][path]==r.digest(r.safe_path(root,path)),"design basis changed")
            for sid in refs-{None}:
                s=model["sources"][sid]
                r.require(model["source_states"][sid]=="SOURCE_MATCH","catalog source stale")
                if s.get("revision"):
                    r.require(old_binding["archived_sources"].get(sid)==
                              {"revision":s["revision"],"path":s["path"],"sha256":s["sha256"]},"archived basis changed")
                else:
                    r.require(old_binding["sources"].get(s["path"])==r.digest(r.safe_path(root,s["path"])),"asset or feature basis changed")
            r.require(old_binding["sources"].get(a["path"])==r.digest(r.safe_path(root,a["path"])),"native file changed")
        except (OSError,ValueError,KeyError,TypeError):
            missing.append({"asset":aid,"reason":"source identity changed or unavailable"});continue
        # A reused fragment is not a new approved inventory. It includes all
        # linked candidate rows as historical context, including other cases
        # that the current designer may need to redisposition.
        selected[aid]={"case":case,"obligations":[{"group":g,"id":q} for g,q in sorted(old_obligations)],
                       "sources":[sources[x] for x in sorted(basis)],"candidate_leads":candidates}
    selected_pairs={plan_review.ref(x["case"]) for x in selected.values()}
    remaining=None if early else []
    if not early:
        for group in plan_review.GROUPS:
            for key,rows in sorted(plan[group].items()):
                for row in rows:
                    if plan_review.ref(row) not in selected_pairs:
                        remaining.append({"group":group,"id":key,"job":row["job"],"case":row["case"]})
    out={"schema_version":1,"status":"REVIEW_REQUIRED","runtime_status":"NOT_RUN","origin_run":origin.name,
         "origin_gate_sha256":r.digest(origin/"gate.json"),"origin_matrix_sha256":r.digest(origin/"test-matrix.json"),
         "current_catalog_sha256":r.catalog_hash(root),"current_plan_sha256":None if early else r.digest(run/"plan.json"),
         "phase":"PRE_DESIGN" if early else "PLAN_REVIEW","target":target,
         "reusable_candidates":selected,"missing":missing,"remaining_obligation_cases":remaining,
         "note":"Historical design fragments only. Review current authority, new candidates, impact, runtime and every obligation; create fresh independent review and execute current native tests."}
    path=r.local_file(run,"design.reuse.json")
    r.write_new(path,out)
    return {"status":"REVIEW_REQUIRED","runtime_status":"NOT_RUN","reusable":len(selected),
            "not_reused":len(missing),"remaining_obligation_cases":None if early else len(remaining),
            "phase":out["phase"],
            "missing":k.page(missing,20,0),"file":path.name,"sha256":r.digest(path)}


def check_draft(root, run):
    """Check draft structure in memory. No jobs, probes, approvals or writes."""
    if any((run / name).exists() for name in ("freeze.json", "gate.json", "plan.json",
                                               "execute-command.json")) or any(run.glob("*.result.json")):
        raise ValueError("check-draft requires a fresh plan.base.json and test-matrix.json")
    base = r.read_json(r.local_file(run, "plan.base.json"))
    data = r.read_json(r.local_file(run, "test-matrix.json"), 10 * 1024 * 1024)
    if base.get("core_workflow") is not True or base.get("knowledge_binding") is not None:
        raise ValueError("use the existing workflow for managed plans")
    if data.get("version") != 1:
        raise ValueError("test-matrix.json requires version 1")
    derived = derive_mappings(data)
    plan = {**derived, **base}
    check_mappings(plan, data)
    jobs = verify.plan_jobs(plan, run, root)
    plan_review.business_checks.bindings(data, jobs)
    documents(plan, data, approved=False)
    return {"status": "DRAFT_ONLY", "cases": len(data["cases"]), "jobs": len(jobs),
            "obligations": {k: len(v) for k, v in derived.items()},
            "pending": "Independent scope, sources, assertions, coverage and policy review; prepare, execute, final review and gate."}


def assemble(root,run):
    """Derive a new plan from one matrix plus reviewed non-coverage inputs."""
    r.require(not (run/"freeze.json").exists() and not (run/"gate.json").exists() and
              not any(run.glob("*.result.json")),"assembly requires fresh run")
    plan=r.read_json(r.local_file(run,"plan.base.json"))
    matrix=r.read_json(r.local_file(run,"test-matrix.json"),10*1024*1024)
    derived=derive_mappings(matrix)
    for group,value in derived.items():
        if group in plan:
            r.require({q:{plan_review.ref(x) for x in refs} for q,refs in plan[group].items()}==
                      {q:{plan_review.ref(x) for x in refs} for q,refs in value.items()},
                      "base plan conflicts with matrix: "+group)
        plan[group]=value
    # Do not guess asset-to-job mappings or any approval. Existing explicit
    # runtime/quality/scope inputs and all original gates remain authoritative.
    verify.plan_jobs(plan,run,root)
    path=r.local_file(run,"plan.json")
    r.write_new(path,plan)
    return {"status":"ASSEMBLED_NOT_FROZEN","file":path.name,"sha256":r.digest(path),
            "obligations":{g:len(v) for g,v in derived.items()},"runtime_status":"NOT_RUN",
            "note":"Complete independent review and scope binding before freeze; no approval generated."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("check-draft","mappings","preview","materialize","reuse","assemble"))
    parser.add_argument("--root", default=".")
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--origin-run")
    parser.add_argument("--target",help="exact feature ID for pre-design reuse before plan exists")
    args = parser.parse_args()
    try:
        root = Path(args.root).resolve()
        run = run_directory(root, args.run_id)
        if args.action == "check-draft":
            print(json.dumps(check_draft(root, run), ensure_ascii=True))
            return 0
        if args.action == "assemble":
            print(json.dumps(assemble(root,run),ensure_ascii=True))
            return 0
        if args.action == "reuse":
            origin=run_directory(root,args.origin_run)
            plan=None if args.target is not None else verify.read(run/"plan.json")
            print(json.dumps(reuse_candidates(root,origin,run,plan,target=args.target),ensure_ascii=True))
            return 0
        data = verify.read(run / "test-matrix.json")
        if args.action == "mappings":
            print(json.dumps(derive_mappings(data), ensure_ascii=True, indent=2))
            return 0
        plan = verify.read(run / "plan.json")
        if args.action == "preview":
            docs = documents(plan, data, approved=False)
            # Preserve readable Chinese on Unicode terminals; a legacy pipe
            # must not crash after a successful design operation.
            if hasattr(sys.stdout,"reconfigure"):
                sys.stdout.reconfigure(errors="backslashreplace")
            print(docs["test-plan.md"])
            counts = {a:sum(x["action"]==a for x in data["candidates"]) for a in sorted(plan_review.ACTIONS)}
            print("候选处置（未验收）：" + json.dumps(counts, ensure_ascii=True))
            return 0
        print(json.dumps({"documents":materialize(root, run, plan, data),"status":"RENDERED_NOT_FROZEN"},ensure_ascii=True))
        return 0
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError) as exc:
        print("BLOCKED: " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
