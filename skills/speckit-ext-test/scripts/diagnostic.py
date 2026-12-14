#!/usr/bin/env python3
"""Bounded, explicit diagnostic attempts. A diagnostic run can never issue acceptance PASS."""
import argparse
import json
import subprocess
import sys

import knowledge as k
import reconcile as r

REQUEST="diagnostic.request.json"
LIMIT=2
ONLY="diagnostic attempt is not fresh acceptance"


def normalized(value,run):
    if isinstance(value,str):
        # Only rewrite exact origin/attempt local directory in reviewed argv/artifact paths.
        return value.replace(str(run).replace("\\","\\\\"),"$RUN").replace(str(run),"$RUN").replace(run.as_posix(),"$RUN")
    if isinstance(value,list):
        return [normalized(x,run) for x in value]
    if isinstance(value,dict):
        return {key:normalized(v,run) for key,v in value.items()}
    return value


def comparable(plan,run):
    # Preserve actual testcase selection, assertions, metrics, browser plans,
    # targets and commands. Do not compare review filenames or run-specific seals.
    fields=("target","baseline","environment","requirements","scenarios","regressions",
            "metrics","browser","jobs","asset_execution","maintenance")
    value={key:plan.get(key) for key in fields}
    kb=plan.get("knowledge_binding")
    if kb is not None:
        value["knowledge"]={key:kb.get(key) for key in ("mode","catalog_sha256","scope","view",
                             "feature_ids","requirement_ids","extra_inputs")}
    rt=plan.get("runtime_binding")
    if rt is not None:
        r.require("data_fixture" not in rt,"owned data fixture diagnostics require separate reviewed recovery")
        r.require(not any(x["required_real"] or x["mode"]=="sandbox" for x in rt["external_segments"]),
                  "external sandbox actions require separate approved acceptance, not diagnostic retry")
        if rt.get("mode")=="native":
            value["runtime"]={key:rt[key] for key in ("mode","config_sha256","inputs","jobs","external_segments")}
            return normalized(value,run)
        comps=[]
        for c in rt["components"]:
            row=dict(c)
            expected=dict(row["expected"])
            instance=expected.pop("instance")
            row["expected"]=expected
            if "launch" in row:
                launch=dict(row["launch"])
                launch["argv"]=[("$INSTANCE" if arg==instance else arg) for arg in launch["argv"]]
                row["launch"]=launch
            comps.append(row)
        value["runtime"]={"config_sha256":rt["config_sha256"],"components":comps,"external_segments":rt["external_segments"],"build_checks":rt.get("build_checks"),
                          "job_targets":{key:{k:v for k,v in row.items() if k!="job_sha256"}
                                         for key,row in rt.get("job_targets",{}).items()}}
    return normalized(value,run)


def evidence(root,origin):
    import verify
    plan=r.read_json(r.local_file(origin,"plan.json"))
    seal=r.read_json(r.local_file(origin,"freeze.json"))
    gate=r.read_json(r.local_file(origin,"gate.json"))
    r.require(not plan.get("diagnostic_of"),"nested diagnostic retries are forbidden")
    r.require(gate["status"] in {"FAIL","BLOCKED"} and bool(gate["job_statuses"]),"original must be a recorded nonpassing attempt")
    r.require(any((origin/(key+".result.json")).is_file() for key in gate["job_statuses"]),
              "original has no actual attempted job")
    r.require(seal["snapshot"]==verify.snapshot(root) and gate["snapshot"]==seal["snapshot"] and
              seal["plan_sha256"]==r.digest(origin/"plan.json") and gate["plan_sha256"]==seal["plan_sha256"],
              "original source/plan identity changed; use fresh acceptance instead")
    verify.check_design(root,origin,seal)
    verify.check_quality(root,origin,seal)
    # Original bound ignored inputs must still match. Comparing path lists
    # alone permits a different effective environment.
    for name,sha in (seal.get("knowledge_binding") or {}).get("sources",{}).items():
        r.require(r.digest(r.safe_path(root,name))==sha,"original bound input changed")
    for name,sha in gate["input_hashes"].items():
        r.require(r.digest(r.local_file(origin,name))==sha,"original evidence changed")
    for job in plan["jobs"]:
        name=job["id"]+".result.json"
        path=r.local_file(origin,name)
        if path.is_file():
            r.require(gate["input_hashes"].get(name)==r.digest(path),"original job identity drift")
            record=r.read_json(path)
            for artifact,sha in record["artifacts"].items():
                r.require(r.digest(r.local_file(origin,artifact))==sha,"original raw evidence changed")
    return plan,seal,gate


def request(root,origin):
    path=r.local_file(origin,REQUEST)
    req=r.read_json(path)
    k.fields(req,("schema_version","original_gate_sha256","attempt_ids","decision","reviewer","provenance",
                  "reason","evidence","evidence_sha256","read_only_side_effects_reviewed"))
    r.require(type(req["schema_version"]) is int and req["schema_version"]==1 and req["decision"]=="APPROVED"
              and req["read_only_side_effects_reviewed"] is True,"explicit diagnostic safety review required")
    k.label(req["reviewer"]);k.label(req["provenance"]);k.label(req["reason"],1000)
    ids=req["attempt_ids"]
    r.require(isinstance(ids,list) and 1<=len(ids)<=LIMIT and len(set(ids))==len(ids)
              and origin.name not in ids,"diagnostic attempt limit exceeded or invalid IDs")
    for value in ids:
        k.ident(value)
    proof=r.local_file(origin,req["evidence"])
    r.require(proof!=path and proof.stat().st_size>0 and r.digest(proof)==req["evidence_sha256"],
              "diagnostic review evidence missing")
    r.require(req["original_gate_sha256"]==r.digest(origin/"gate.json"),"original gate changed")
    # Once an attempt has been frozen, do not accept rewritten requests with
    # additional IDs. This is an integrity guard, not resistance to malicious
    # arbitrary deletion/rewriting of local evidence.
    for prior in (root/r.RUNS).glob("*/freeze.json"):
        if prior.parent.is_symlink():
            raise ValueError("redirected diagnostic history")
        old=r.read_json(prior).get("diagnostic_binding")
        if old and old["origin_run"]==origin.name:
            r.require(old["request_sha256"]==r.digest(path) and prior.parent.name in ids,
                      "diagnostic request changed after an attempt")
    return req


def contract(root,run,plan):
    spec=plan.get("diagnostic_of")
    if spec is None:
        return None
    k.fields(spec,("origin_run","request_sha256"))
    origin=r.run_directory(root,spec["origin_run"])
    r.require(origin!=run,"diagnostic attempt must use a fresh run")
    req=request(root,origin)
    r.require(r.digest(origin/REQUEST)==spec["request_sha256"] and run.name in req["attempt_ids"],
              "attempt not authorized in bounded request")
    original,seal,gate=evidence(root,origin)
    r.require(comparable(original,origin)==comparable(plan,run),"diagnostic plan is not comparable to original")
    import verify
    r.require(verify.quality_binding(root,run,plan)==seal.get("quality_binding"),
              "diagnostic quality exception changed")
    # Repeated independent acceptance design and environment review remain mandatory.
    return {"origin_run":origin.name,"original_gate_sha256":req["original_gate_sha256"],
            "request_sha256":spec["request_sha256"],"attempt_index":req["attempt_ids"].index(run.name)+1,
            "limit":len(req["attempt_ids"]),"runtime_bound":plan.get("runtime_binding") is not None}


def report(root,origin):
    import verify
    req=request(root,origin)
    _,_,original=evidence(root,origin)
    rows=[]
    for attempt in req["attempt_ids"]:
        path=root/r.RUNS/attempt
        if not path.is_dir() or not (path/"gate.json").is_file():
            rows.append({"run_id":attempt,"status":"NOT_RUN_OR_INCOMPLETE"})
            continue
        run=r.run_directory(root,attempt)
        try:
            plan=r.read_json(r.local_file(run,"plan.json"))
            bound=contract(root,run,plan)
            seal=verify.frozen(root,run)
            r.require(seal.get("diagnostic_binding")==bound,"diagnostic binding mismatch")
            gate=r.read_json(run/"gate.json")
            calculated=verify.gate(root,run,plan,verify.plan_jobs(plan,run,root),seal)
            r.require({k:v for k,v in calculated.items() if k!="evaluated_at"}==
                      {k:v for k,v in gate.items() if k!="evaluated_at"},"diagnostic evidence changed")
            if gate["status"]=="FAIL":
                state="FAILURE_OBSERVED"
            elif gate["status"]=="BLOCKED" and gate["blocked"]==[ONLY] and not gate["failures"]:
                state="NO_FAILURE_OBSERVED"
            else:
                state="INCONCLUSIVE"
            rows.append({"run_id":attempt,"status":state,"gate_status":gate["status"],"runtime_bound":bound["runtime_bound"]})
        except (OSError,ValueError,KeyError,TypeError,AttributeError,subprocess.SubprocessError):
            rows.append({"run_id":attempt,"status":"INCONCLUSIVE"})
    status="VARIATION_OBSERVED" if any(x["status"]=="NO_FAILURE_OBSERVED" for x in rows) else (
        "FAILURE_OBSERVED_AGAIN" if any(x["status"]=="FAILURE_OBSERVED" for x in rows) else "INCONCLUSIVE")
    return {"status":status,"original_status":original["status"],"original_gate_sha256":req["original_gate_sha256"],
            "attempts":rows,"runtime_status":"HISTORICAL_ONLY",
            "note":"Variation is not proof of flaky root cause. Original verdict remains unchanged; no acceptance PASS."}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",default=".")
    p.add_argument("--origin-run",required=True)
    args=p.parse_args()
    try:
        root=k.project(args.root)
        print(json.dumps(report(root,r.run_directory(root,args.origin_run)),ensure_ascii=False,indent=2))
        return 0
    except (OSError,ValueError,KeyError,TypeError,AttributeError,subprocess.SubprocessError) as exc:
        print(json.dumps({"status":"BLOCKED","error_type":type(exc).__name__}),file=sys.stderr)
        return 2


if __name__=="__main__":
    sys.exit(main())
