#!/usr/bin/env python3
"""Legacy managed-catalog maintenance, current evidence verification and history.
New lightweight projects use references/core-workflow.md and scripts/feature_index.py, not this catalog-bound CLI.
No business edits, automatic approvals, inferred defect diagnoses or new acceptance PASS.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
import sys

import knowledge as k
import reconcile as r
import runtime
import verify

ROOTS=["specs",".specify/bugs",".specify/memory"]
CLASSES={"KNOWLEDGE_STALE","TEST_DEFECT","PRODUCT_DEFECT","ENVIRONMENT","FLAKY","UNKNOWN"}
DIMENSIONS={"preconditions","operations","interfaces","data","side_effects","entrypoints"}


def model_at(root):
    r.require(r.catalog_hash(root) is not None,"catalog missing: discover and review candidates first")
    return k.validate(root,k.read_catalog(root,k.CATALOG))


def checks(model,features):
    """Stable content-derived operation/check IDs, including entrypoint locators."""
    out={}
    for fid in sorted(features):
        f=model["features"][fid]
        r.require(f["lifecycle"]!="RETIRED","retired feature is not an executable maintenance target")
        seen=set()
        for dimension in sorted(DIMENSIONS):
            values=f["entrypoints"] if dimension=="entrypoints" else f["details"][dimension]
            for value in values:
                token=runtime.canonical([fid,dimension,value])
                if token in seen:
                    continue
                seen.add(token)
                out[token]={"feature":fid,"dimension":dimension,"value":value}
    return out


def inventory(root,run,target,roots):
    """Read project once; full details remain local. No state promotion or mutation."""
    r.require(not (run/"freeze.json").exists(),"inventory requires unfrozen run")
    model=model_at(root)
    active={i for i,f in model["features"].items() if f["lifecycle"]!="RETIRED"}
    selected=active if target=="all" else k.refs([target],active,True)
    first=k.audit(root,model,roots,100,0)
    # The audit's first page is bounded. Preserve counts and explicitly require
    # inspection of any omitted issues; do not claim full completeness.
    delta=r.git_changes(root,None)
    records=checks(model,selected)
    value={"schema_version":1,"workspace":r.identity(root),"head":r.head(root),
           "catalog_sha256":r.catalog_hash(root),"target":target,"feature_ids":sorted(selected),
           "checks":records,"feature_states":{x:model["feature_states"][x] for x in selected},
           "known_defects":{i:d for i,d in model["known_defects"].items() if set(d["feature_ids"])&selected},
           "audit":first,"git_unknown":delta["unknown"],"coverage":"UNKNOWN",
           "runtime_status":"NOT_RUN","status":"REVIEW_REQUIRED"}
    path=r.local_file(run,"maintenance.inventory.json")
    r.write_new(path,value)
    return {"status":"REVIEW_REQUIRED","inventory":path.name,"sha256":r.digest(path),
            "features":len(selected),"operation_checks":len(records),"audit_issues":first["issues"]["total"],
            "audit_omitted":max(0,first["issues"]["total"]-len(first["issues"]["items"])),
            "runtime_status":"NOT_RUN","note":"Inspect unknowns and complete actual maintenance plan; inventory cannot grant PASS."}


def plan_contract(root,run,plan):
    """Pre-execution maintenance scope binding; also recomputed during strict gate."""
    spec=plan.get("maintenance")
    if spec is None:
        return None
    k.fields(spec,("schema_version","mode","feature_ids","checks"))
    r.require(type(spec["schema_version"]) is int and spec["schema_version"]==1 and
              spec["mode"] in {"all","scoped"},"invalid maintenance plan")
    model=model_at(root)
    active={i for i,f in model["features"].items() if f["lifecycle"]!="RETIRED"}
    selected=k.refs(spec["feature_ids"],active,True)
    if spec["mode"]=="all":
        r.require(selected==active,"full maintenance omitted an active feature")
    binding=plan.get("knowledge_binding")
    r.require(binding is not None and selected<=set(binding["feature_ids"]),"maintenance must be included in strict scope")
    r.require(plan.get("runtime_binding") is not None,"maintenance operation validation needs reviewed runtime identity")
    expected=checks(model,selected)
    rows=spec["checks"]
    r.require(isinstance(rows,dict) and set(rows)==set(expected),"maintenance check omitted or invented")
    jobs={j["id"]:j for j in plan["jobs"]}
    for token,row in rows.items():
        k.fields(row,("job","case","artifact"))
        r.require(row["job"] in jobs and row["artifact"] in jobs[row["job"]].get("artifacts",[]),
                  "operation needs distinct planned raw evidence")
        pair={"job":row["job"],"case":row["case"]}
        r.require(pair in plan["regressions"].get("feature:"+expected[token]["feature"],[]),
                  "operation not mapped to feature regression")
        r.require(jobs[row["job"]].get("junit"),"operation needs native testcase evidence")
        if plan["browser"]["required"] and expected[token]["dimension"]=="entrypoints" and expected[token]["value"]["kind"]=="page":
            r.require(any(x["job"]==row["job"] and x["case"]==row["case"] for x in plan["browser"].get("cases",[])),
                      "page entrypoint requires actual browser case")
    return {"catalog_sha256":r.catalog_hash(root),"feature_ids":sorted(selected),"checks":expected,
            "plan_sha256":runtime.canonical(spec)}


def original_gate(root,run):
    """Recalculate original strict verdict from exact frozen current inputs; no new gate."""
    original=r.read_json(r.local_file(run,"gate.json"))
    plan=r.read_json(r.local_file(run,"plan.json"))
    seal=verify.frozen(root,run)
    jobs=verify.plan_jobs(plan,run,root)
    calculated=verify.gate(root,run,plan,jobs,seal)
    r.require({a:b for a,b in original.items() if a!="evaluated_at"}==
              {a:b for a,b in calculated.items() if a!="evaluated_at"},"original gate or evidence no longer matches")
    verify.frozen(root,run)
    return plan,seal,jobs,original


def native(run,jobs,gate,job,case,artifact=None):
    """Verify captured native result and optional raw artifact for exact case."""
    r.require(job in jobs and jobs[job].get("junit"),"unknown native job")
    name=job+".result.json"
    record_path=r.local_file(run,name)
    r.require(gate["input_hashes"].get(name)==r.digest(record_path),"native job record drift")
    record=r.read_json(record_path)
    xml=r.local_file(run,jobs[job]["junit"])
    r.require(record["artifacts"].get(xml.name)==r.digest(xml),"native report drift")
    cases=verify.parse_junit(xml)
    r.require(case in cases,"native case not actually executed")
    evidence={name:r.digest(record_path),xml.name:r.digest(xml)}
    if artifact is not None:
        r.require(artifact in jobs[job].get("artifacts",[]),"unplanned operation artifact")
        path=r.local_file(run,artifact)
        r.require(path.is_file() and path.stat().st_size>0 and record["artifacts"].get(artifact)==r.digest(path),
                  "operation artifact missing or changed")
        evidence[artifact]=r.digest(path)
    return cases[case],evidence


def review_record(root,run,plan,seal,jobs,gate,review):
    contract=plan_contract(root,run,plan)
    r.require(contract is not None,"explicit maintenance plan missing")
    k.fields(review,("schema_version","gate_sha256","plan_sha256","reviewer","provenance","evidence",
                     "evidence_sha256","checks","issues","unknowns_resolved"))
    r.require(type(review["schema_version"]) is int and review["schema_version"]==1 and
              review["gate_sha256"]==r.digest(run/"gate.json") and
              review["plan_sha256"]==seal["plan_sha256"],"maintenance review not bound to original evidence")
    k.label(review["reviewer"]);k.label(review["provenance"])
    r.require(type(review["unknowns_resolved"]) is bool,"unknown resolution must be explicit")
    ep=r.local_file(run,review["evidence"])
    r.require(ep.name!="maintenance.review.json" and ep.stat().st_size>0 and
              r.digest(ep)==review["evidence_sha256"],"independent maintenance evidence unavailable")
    model=model_at(root)
    feature_ids=set(contract["feature_ids"])
    rows=review["checks"]
    r.require(isinstance(rows,dict) and set(rows)==set(contract["checks"]),"maintenance review must disposition every operation")
    check_rows={}
    proof={"maintenance.review.json":r.digest(run/"maintenance.review.json"),ep.name:r.digest(ep),
           "gate.json":r.digest(run/"gate.json"),"freeze.json":r.digest(run/"freeze.json"),
           "plan.json":r.digest(run/"plan.json")}
    for token,row in rows.items():
        k.fields(row,("decision","reason"))
        r.require(row["decision"] in {"VERIFIED","FAILED","UNVERIFIED"},"invalid operation decision")
        k.label(row["reason"],1000)
        plan_row=plan["maintenance"]["checks"][token]
        result="UNVERIFIED"
        try:
            status,files=native(run,jobs,gate,plan_row["job"],plan_row["case"],plan_row["artifact"])
            proof.update(files)
            if row["decision"]=="VERIFIED":
                r.require(status=="PASS" and gate["status"]=="PASS" and gate.get("runtime_identity") in {"RECORDED_MATCH","REVIEWED_NATIVE"},
                          "operation verification requires current passing native/runtime/gate evidence")
                result="VERIFIED_IN_RUN"
            elif row["decision"]=="FAILED" and status=="FAIL":
                result="FAILED_IN_RUN"
        except (OSError,ValueError,KeyError,TypeError):
            r.require(row["decision"]!="VERIFIED","operation proof incomplete")
        check_rows[token]={"feature":contract["checks"][token]["feature"],"status":result,
                          "job":plan_row["job"],"case":plan_row["case"],"artifact":plan_row["artifact"]}
    issues=[]
    seen=set()
    r.require(isinstance(review["issues"],list),"issue dispositions must be explicit")
    for row in review["issues"]:
        k.fields(row,("id","classification","feature_ids","asset_ids","job","case","evidence","evidence_sha256","reason"))
        key=k.ident(row["id"])
        r.require(key not in seen and row["classification"] in CLASSES,"invalid/duplicate issue")
        seen.add(key)
        fs=k.refs(row["feature_ids"],feature_ids,True)
        aa=k.refs(row["asset_ids"],set(model["assets"]))
        r.require(all(set(model["assets"][a]["feature_ids"])&fs for a in aa),"issue asset not related")
        k.label(row["reason"],1000)
        ev=r.local_file(run,row["evidence"])
        r.require(ev.stat().st_size>0 and r.digest(ev)==row["evidence_sha256"],"issue evidence missing")
        proof[ev.name]=r.digest(ev)
        if row["classification"]=="PRODUCT_DEFECT":
            r.require(gate["status"]=="FAIL" and aa,"product diagnosis requires real failing native evidence and regression asset")
            actual,files=native(run,jobs,gate,row["job"],row["case"])
            r.require(actual=="FAIL","product diagnosis not supported by failing native testcase")
            r.require(any(plan.get("asset_execution",{}).get(a,{}).get("job")==row["job"] and
                          plan.get("asset_execution",{}).get(a,{}).get("case")==row["case"] for a in aa),
                      "product defect missing actual regression mapping")
            proof.update(files)
        # Other categories are reviewed diagnoses, not mechanically proven root causes.
        issues.append({"id":key,"classification":row["classification"],"feature_ids":sorted(fs),
                       "asset_ids":sorted(aa),"job":row["job"],"case":row["case"],"evidence":ev.name,
                       "evidence_sha256":row["evidence_sha256"]})
    states={}
    for fid in contract["feature_ids"]:
        relevant=[x for x in check_rows.values() if x["feature"]==fid]
        has_issue=any(fid in x["feature_ids"] for x in issues)
        if model["feature_states"][fid]=="STALE":
            state="STALE"
        elif (relevant and all(x["status"]=="VERIFIED_IN_RUN" for x in relevant)
              and not has_issue and review["unknowns_resolved"] is True and not model["features"][fid]["unknowns"]
              and model["features"][fid]["lifecycle"]=="ACTIVE"):
            state="VERIFIED_IN_RUN"
        else:
            state="UNVERIFIED"
        states[fid]=state
    asset_states={}
    for aid,mapping in plan.get("asset_execution",{}).items():
        if aid not in model["assets"]:
            continue
        asset=model["assets"][aid]
        if not set(asset["feature_ids"])&feature_ids:
            continue
        actual="UNVERIFIED"
        if gate["status"]=="PASS" and gate.get("runtime_identity") in {"RECORDED_MATCH","REVIEWED_NATIVE"} and model["asset_states"][aid]!="STALE":
            status,files=native(run,jobs,gate,mapping["job"],mapping["case"])
            proof.update(files)
            if status=="PASS" and all(states.get(x)=="VERIFIED_IN_RUN" for x in asset["feature_ids"]):
                actual="VALID_IN_RUN"
        asset_states[aid]=actual
    maintenance_status="PRODUCT_FAILURE" if any(x["classification"]=="PRODUCT_DEFECT" for x in issues) else (
        "VERIFIED_SCOPE" if states and all(x=="VERIFIED_IN_RUN" for x in states.values()) and gate["status"]=="PASS" else "INCOMPLETE")
    return {"schema_version":1,"workspace":r.identity(root),"snapshot":seal["snapshot"],
            "catalog_sha256":contract["catalog_sha256"],"run_id":run.name,"gate_status":gate["status"],
            "maintenance_status":maintenance_status,
            "features":states,"assets":asset_states,"checks":check_rows,"issues":issues,"proof":proof,
            "status":"RECORDED_HISTORICAL_EVIDENCE",
            "note":"Verified in the named run only. Current reuse needs actual source/identity review and fresh execution."}


def record(root,run):
    plan,seal,jobs,gate=original_gate(root,run)
    review=r.read_json(r.local_file(run,"maintenance.review.json"))
    value=review_record(root,run,plan,seal,jobs,gate,review)
    verify.frozen(root,run)
    r.require(all(r.digest(r.local_file(run,name))==sha for name,sha in value["proof"].items()),"maintenance evidence changed")
    path=r.local_file(run,"maintenance.result.json")
    r.write_new(path,value)
    return {"status":value["status"],"gate_status":value["gate_status"],"maintenance_status":value["maintenance_status"],
            "features":dict(Counter(value["features"].values())),"assets":dict(Counter(value["assets"].values())),
            "issues":dict(Counter(x["classification"] for x in value["issues"])),"record":path.name,
            "sha256":r.digest(path),"note":value["note"]}


def history(root,target,limit,offset):
    """Bounded local history with evidence integrity, never a current PASS."""
    rows=[]
    unknown=0
    directory=root/r.RUNS
    r.require(directory.resolve()==directory,"redirected runs directory")
    current=r.catalog_hash(root)
    snap=verify.snapshot(root)
    if directory.is_dir():
        for run in sorted(directory.iterdir()):
            if run.is_symlink() or not run.is_dir():
                continue
            p=run/"maintenance.result.json"
            if not p.is_file():
                continue
            try:
                value=r.read_json(r.local_file(run,p.name))
                r.require(value["schema_version"]==1 and value["workspace"]==r.identity(root) and
                          value["run_id"]==run.name,"historical identity mismatch")
                r.require(all(r.digest(r.local_file(run,name))==sha for name,sha in value["proof"].items()),"history evidence changed")
                # Never trust a stored projection as authoritative. Current records
                # can be recomputed, historical ones retain only reviewed leads.
                if value["snapshot"]==snap and value["catalog_sha256"]==current:
                    plan,seal,jobs,gate=original_gate(root,run)
                    review=r.read_json(r.local_file(run,"maintenance.review.json"))
                    r.require(review_record(root,run,plan,seal,jobs,gate,review)==value,"maintenance projection changed")
                else:
                    review=r.read_json(r.local_file(run,"maintenance.review.json"))
                    original=r.read_json(r.local_file(run,"gate.json"))
                    r.require(review["gate_sha256"]==r.digest(run/"gate.json") and original["status"]==value["gate_status"],
                              "historical review or gate mismatch")
                    expected_issues=[{key:row[key] for key in ("id","classification","feature_ids","asset_ids","job","case","evidence","evidence_sha256")} for row in review["issues"]]
                    for row in expected_issues:
                        row["feature_ids"]=sorted(row["feature_ids"])
                        row["asset_ids"]=sorted(row["asset_ids"])
                    r.require(value["issues"]==expected_issues,"historical issue projection mismatch")
                if target!="all" and target not in value["features"] and target not in value["assets"]:
                    if not any(x["id"]==target for x in value["issues"]):
                        continue
                status="SOURCE_MATCH_REVIEW_REQUIRED" if value["snapshot"]==snap and value["catalog_sha256"]==current else "STALE"
                rows.append({"run_id":run.name,"state":status,"gate_status":value["gate_status"],
                             "features":value["features"] if status!="STALE" else {i:"STALE" for i in value["features"]},
                             "assets":value["assets"] if status!="STALE" else {i:"STALE" for i in value["assets"]},"issues":value["issues"],
                             "record_sha256":r.digest(p)})
            except (OSError,ValueError,TypeError,KeyError,AttributeError):
                unknown+=1
    return {"status":"HISTORICAL_ONLY","runtime_status":"NOT_RUN","unreadable_or_changed_records":unknown,
            "records":k.page(rows,limit,offset),"note":"Local history is an advisory regression lead. No current acceptance or inferred product diagnosis."}


def trust(root,run,target,limit=20,offset=0):
    """Recalculate one exact maintenance record, never scan history or issue PASS.

    FRESH/VALID describe evidence-backed knowledge and test design for the
    exact bound source/configuration snapshot, not present application state.
    A source change outside the mapped feature is conservative STALE until
    actual impact is reviewed; no unproven cross-snapshot promotion.
    """
    model=model_at(root)
    r.require(target=="all" or target in model["features"] or target in model["assets"],
              "unknown exact feature or asset ID")
    selected_f=set(model["features"]) if target=="all" else (
        {target} if target in model["features"] else set(model["assets"][target]["feature_ids"]))
    selected_a=set(model["assets"]) if target=="all" else (
        {target} if target in model["assets"] else set(model["features"][target]["asset_ids"]))
    selected_f={f for f in selected_f if model["features"][f]["lifecycle"]!="RETIRED"}
    selected_a={a for a in selected_a if model["assets"][a].get("lifecycle","ACTIVE")=="ACTIVE"}
    result={"status":"KNOWLEDGE_PROJECTION_ONLY","runtime_status":"NOT_RUN",
            "run_id":run.name,"target":target,"coverage":"UNKNOWN","evidence_state":"UNVERIFIED"}
    fs={f:"UNVERIFIED" for f in selected_f}
    aa={a:"UNVERIFIED" for a in selected_a}
    try:
        path=r.local_file(run,"maintenance.result.json")
        proof_hash=r.digest(path)
        value=r.read_json(path)
        r.require(value["schema_version"]==1 and value["workspace"]==r.identity(root) and
                  value["run_id"]==run.name,"maintenance record identity mismatch")
        r.require(all(r.digest(r.local_file(run,name))==sha for name,sha in value["proof"].items()),
                  "maintenance proof changed")
        if value["snapshot"]!=verify.snapshot(root) or value["catalog_sha256"]!=r.catalog_hash(root):
            # Historical projections cannot assert current coverage. Only mark
            # known requested records stale; do not trust editable stored states.
            result["evidence_state"]="STALE"
            fs={f:"STALE" for f in selected_f}
            aa={a:"STALE" for a in selected_a}
        else:
            plan,seal,jobs,gate=original_gate(root,run)
            review=r.read_json(r.local_file(run,"maintenance.review.json"))
            r.require(review_record(root,run,plan,seal,jobs,gate,review)==value,
                      "maintenance projection changed")
            r.require(r.digest(path)==proof_hash,"maintenance record changed")
            result["evidence_state"]="RECALCULATED"
            result["record_sha256"]=r.digest(path)
            result["original_gate_status"]=gate["status"]
            for f in selected_f:
                if model["feature_states"][f]=="STALE":
                    fs[f]="STALE"
                elif value["features"].get(f)=="VERIFIED_IN_RUN":
                    fs[f]="FRESH"
            for a in selected_a:
                if model["asset_states"][a]=="STALE":
                    aa[a]="STALE"
                elif value["assets"].get(a)=="VALID_IN_RUN":
                    aa[a]="VALID"
    except (OSError,ValueError,KeyError,TypeError,AttributeError,subprocess.SubprocessError):
        result["evidence_state"]="UNVERIFIED"
        fs={f:"STALE" if model["feature_states"][f]=="STALE" else "UNVERIFIED" for f in selected_f}
        aa={a:"STALE" if model["asset_states"][a]=="STALE" else "UNVERIFIED" for a in selected_a}
    rows=[{"id":f,"kind":"feature","state":v} for f,v in sorted(fs.items())]
    rows.extend({"id":a,"kind":"asset","state":v} for a,v in sorted(aa.items()))
    result["states"]=k.page(rows,limit,offset)
    result["counts"]=dict(Counter(x["state"] for x in rows))
    result["note"]="FRESH/VALID are exact-snapshot historical knowledge/asset evidence, not live runtime or current acceptance. Any source/config/evidence drift invalidates reuse; run current tests."
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=("inventory","record","history","trust"))
    p.add_argument("--root",default=".")
    p.add_argument("--run-id")
    p.add_argument("--target",default="all")
    p.add_argument("--spec-root",action="append")
    p.add_argument("--limit",type=int,default=10)
    p.add_argument("--offset",type=int,default=0)
    args=p.parse_args()
    try:
        root=k.project(args.root)
        if args.action=="history":
            result=history(root,args.target,args.limit,args.offset)
        else:
            run=r.run_directory(root,args.run_id)
            if args.action=="trust":
                result=trust(root,run,args.target,args.limit,args.offset)
            else:
                result=inventory(root,run,args.target,args.spec_root or ROOTS) if args.action=="inventory" else record(root,run)
        print(json.dumps(result,ensure_ascii=True,indent=2))
        return 0
    except (OSError,ValueError,KeyError,TypeError,AttributeError,subprocess.SubprocessError) as exc:
        print(json.dumps({"status":"BLOCKED","error_type":type(exc).__name__,
                          "note":"Inspect actual inputs and preserve original evidence."}),file=sys.stderr)
        return 2


if __name__=="__main__":
    sys.exit(main())
