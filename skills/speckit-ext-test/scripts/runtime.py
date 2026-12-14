#!/usr/bin/env python3
"""Reviewed runtime identity checks; loopback HTTP only, no inferred environment safety."""
import argparse
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import subprocess
import sys
import urllib.request
import urllib.parse
import uuid
import knowledge as k
import reconcile as r
import fixture_data
import runtime_assets
import runtime_usage

CONFIG=".specify/verification/config.json"
KINDS={"frontend","backend","database","worker","cli"}
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        raise ValueError("identity endpoint redirects are forbidden")

def canonical(x):
    return r.sha(json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode())

def endpoint(value):
    u=urllib.parse.urlsplit(value)
    r.require(u.scheme=="http" and u.hostname and u.port and not u.username and not u.password
              and not u.query and not u.fragment,"explicit loopback HTTP endpoint required")
    r.require(ipaddress.ip_address(u.hostname).is_loopback,"nonloopback endpoint requires separately supported adapter")
    return value

def contract(root,run,plan):
    spec=plan.get("runtime_binding")
    directory=root/r.RUNS
    r.require(directory.resolve()==directory,"redirected run directory")
    r.require(not any(p.parent!=run for p in directory.glob("*/runtime.pending.json")),
              "another run has an unresolved runtime session")
    config_path=root/CONFIG
    r.require(config_path.resolve()==config_path,"redirected runtime config")
    configured=r.read_json(config_path) if config_path.is_file() else {}
    r.require(not any(x.parent!=run for x in directory.glob("*/"+fixture_data.PENDING)),
              "another run has unresolved owned test data")
    if spec is None:
        r.require(not (run/fixture_data.PENDING).exists(),"unresolved owned test data")
        r.require(not (run/"runtime.pending.json").exists(),"unresolved owned runtime session")
        r.require(not configured.get("runtime_identity_required"),
                  "managed acceptance requires runtime identity binding")
        r.require(not (plan.get("core_workflow") is True and plan.get("browser", {}).get("required")),
                  "core Web acceptance requires reviewed native or enhanced runtime evidence")
        # Registered executable service entrypoints must not silently take
        # the old unbound path. Pure in-process module fixtures remain valid.
        knowledge=plan.get("knowledge_binding")
        if knowledge is not None and r.catalog_hash(root) is not None:
            model=k.validate(root,k.read_catalog(root,k.CATALOG))
            selected=k.refs(knowledge["feature_ids"],set(model["features"]))
            kinds={e["kind"] for f in selected for e in model["features"][f]["entrypoints"]}
            r.require(not plan.get("browser",{}).get("required") and not kinds-{"module"} and
                      all(model["features"][f]["entrypoints"] for f in selected),
                      "managed service or unknown entrypoints require reviewed runtime identity")
        return None
    native=spec.get("mode")=="native"
    if native:
        k.fields(spec,("schema_version","mode","config_sha256","inputs","jobs","review","review_sha256","external_segments"))
        r.require(not configured.get("runtime_identity_required") or configured.get("runtime_evidence_mode")=="native",
                  "project requires instrumented runtime; native evidence needs explicit project policy")
    else:
        k.fields(spec,("schema_version","config_sha256","components","review","review_sha256","external_segments"),("data_fixture","build_checks","job_targets",))
    r.require(spec["schema_version"]==1,"unsupported runtime contract")
    r.require(config_path.resolve()==config_path and r.digest(config_path)==spec["config_sha256"],"runtime config drift")
    env=configured.get("environment",{})
    r.require(isinstance(env,dict) and env.get("mode","development") in {"development","isolated-test"} and
              str(env.get("name","")).lower() not in {"prod","production","live"},"unsafe environment")
    if env.get("mode")=="isolated-test":
        r.require(env.get("approved") is True and bool(env.get("approval_reference")),"isolated environment approval missing")
    review_path=r.local_file(run,spec["review"])
    r.require(r.digest(review_path)==spec["review_sha256"],"runtime review changed")
    review=r.read_json(review_path)
    k.fields(review,("schema_version","contract_sha256","decision","reviewer","provenance","evidence","evidence_sha256","targets_reviewed","side_effects_reviewed"))
    r.require(review["schema_version"]==1 and review["decision"]=="APPROVED" and review["targets_reviewed"] is True and review["side_effects_reviewed"] is True,"runtime safety review missing")
    k.label(review["reviewer"]);k.label(review["provenance"])
    r.require(review["contract_sha256"]==canonical({a:b for a,b in spec.items() if a not in {"review","review_sha256"}}),"runtime review does not bind contract")
    evidence=r.local_file(run,review["evidence"])
    r.require(evidence!=review_path and evidence.stat().st_size>0 and r.digest(evidence)==review["evidence_sha256"],"runtime evidence missing")
    segments=spec["external_segments"]
    r.require(isinstance(segments,list),"external segments must be explicit")
    segment_ids=set()
    for s in segments:
        k.fields(s,("id","required_real","mode"),("evidence",))
        sid=k.ident(s["id"])
        r.require(sid not in segment_ids,"duplicate external segment")
        segment_ids.add(sid)
        r.require(type(s["required_real"]) is bool and s["mode"] in {"sandbox","simulated","not_applicable"},"unsafe external segment")
        r.require(not s["required_real"] or s["mode"]=="sandbox","required external real segment absent")
        if s["required_real"]:
            ev=s.get("evidence")
            k.fields(ev,("job","artifact"))
            r.require(any(j["id"]==ev["job"] and ev["artifact"] in j.get("artifacts",[]) for j in plan["jobs"]),
                      "required sandbox segment needs planned native evidence")
    if native:
        return native_contract(root,plan,spec,evidence)
    components=spec["components"]
    r.require(isinstance(components,list) and components,"runtime components missing")
    ids=set(); kinds=set()
    for c in components:
        k.fields(c,("id","kind","url","expected","inputs"),("launch",))
        key=k.ident(c["id"])
        r.require(key not in ids and c["kind"] in KINDS,"duplicate or unknown component")
        ids.add(key);kinds.add(c["kind"])
        endpoint(c["url"])
        expected=c["expected"]
        k.fields(expected,("build","config","target","instance"))
        for v in expected.values():
            r.require(isinstance(v,str) and k.HASH.fullmatch(v),"identity must use nonsecret SHA256 tokens")
        r.require(isinstance(c["inputs"],dict) and c["inputs"],"component source/build inputs missing")
        for path,digest in c["inputs"].items():
            p=r.safe_path(root,path)
            r.require(p.is_file() and r.digest(p)==digest,"runtime build/source input drift")
        r.require(expected["build"]==canonical(c["inputs"]),"build identity not bound to reviewed input files")
        r.require(expected["config"]==spec["config_sha256"],"effective config identity mismatch")
        if "launch" in c:
            launch=c["launch"]
            k.fields(launch,("argv","cwd","executable_sha256","startup_timeout","foreground_single_process"))
            argv=launch["argv"]
            r.require(isinstance(argv,list) and argv and all(isinstance(x,str) and x and "\x00" not in x for x in argv),"invalid launch arguments")
            exe=Path(argv[0])
            r.require(exe.is_absolute() and exe.is_file() and r.digest(exe)==launch["executable_sha256"],"launch executable identity mismatch")
            cwd=root if launch["cwd"]=="." else k.direct(root,launch["cwd"])
            r.require(cwd.is_dir() and launch["foreground_single_process"] is True,"only reviewed foreground single-process launch supported")
            r.require(type(launch["startup_timeout"]) is int and 1<=launch["startup_timeout"]<=120,"invalid startup timeout")
    if plan.get("browser",{}).get("required"):
        r.require({"frontend","backend"}<=kinds,"Web identity requires frontend and backend")
        base=plan["browser"].get("base_url")
        r.require(isinstance(base,str),"reviewed browser base URL missing")
        u=urllib.parse.urlsplit(base)
        r.require(any(c["kind"]=="frontend" and urllib.parse.urlsplit(c["url"]).netloc==u.netloc for c in components),"browser target identity mismatch")
    if env.get("database_identity"):
        r.require("database" in kinds,"configured database identity missing")
    bound={"contract_sha256":canonical(spec),"review_evidence_sha256":r.digest(evidence),"components":components,"external_segments":segments,
           "job_targets":runtime_usage.contract(root,plan,spec)}
    if "data_fixture" in spec:
        r.require(any("launch" in c for c in components),"owned data requires supervised foreground session")
        bound["data_fixture"]=fixture_data.validate(root,run,spec["data_fixture"],configured,components)
    if "build_checks" in spec:
        bound["build_checks"]=runtime_assets.validate(root,spec["build_checks"])
    return bound

def native_contract(root,plan,spec,evidence):
    """Use existing project evidence and real independent review, not an agent-specific protocol.
    Artifact binding is mechanical. Its meaning and actual environment are reviewed separately.
    No commands, probes or application changes are invented here.
    """
    inputs=spec["inputs"]
    r.require(isinstance(inputs,dict) and bool(inputs),"native runtime requires reviewed build/config inputs")
    for name,sha in inputs.items():
        path=r.safe_path(root,name)
        r.require(path.is_file() and path.resolve()==path and r.digest(path)==sha,
                  "native runtime input missing or changed")
    jobs={j["id"]:j for j in plan["jobs"]}
    rows=spec["jobs"]
    r.require(isinstance(rows,dict) and set(rows)==set(jobs),"native runtime review must cover every job")
    browser={x["job"] for x in plan["browser"].get("cases",[])} if plan["browser"]["required"] else set()
    live=False
    for key,row in rows.items():
        k.fields(row,("kind","artifacts","reason"))
        k.label(row["reason"],1000)
        names=row["artifacts"]
        r.require(isinstance(names,list) and len(set(names))==len(names) and
                  set(names)<=set(jobs[key].get("artifacts",[])),"native evidence must be planned raw job artifacts")
        r.require(row["kind"] in {"service","local"},"unknown native job applicability")
        if row["kind"]=="service":
            live=True
            r.require(names,"service job requires actual raw runtime evidence beyond JUnit")
        else:
            r.require(key not in browser,"browser job cannot omit runtime evidence")
        if key in browser:
            required={x["trace"] for x in plan["browser"]["cases"] if x["job"]==key}
            r.require(required<=set(names),"native browser runtime evidence requires original case traces")
    r.require(live,"runtime verification requires at least one actual service job")
    return {"mode":"native","contract_sha256":canonical(spec),"review_evidence_sha256":r.digest(evidence),
            "components":[],"inputs":inputs,"jobs":rows,"external_segments":spec["external_segments"]}


def native_final(run,bound,plan,seal,review,hashes):
    """Bind the existing independent final review to actual captured native evidence.
    A declaration without actual raw artifacts or review provenance cannot pass.
    This does not mechanically prove arbitrary report semantics.
    """
    row=review.get("runtime_native")
    k.fields(row,("decision","reviewer","provenance","plan_sha256","records","evidence_sha256"))
    r.require(row["decision"]=="APPROVED" and row["plan_sha256"]==seal["plan_sha256"],
              "native runtime final review missing or not bound to plan")
    k.label(row["reviewer"]);k.label(row["provenance"])
    matrix=r.read_json(r.local_file(run,"test-matrix.json"),10*1024*1024)
    r.require(row["reviewer"].strip()!=matrix["review"]["designer"].strip(),
              "native runtime review requires independent reviewer")
    ev=r.local_file(run,review["review_evidence"])
    r.require(ev.stat().st_size>0 and r.digest(ev)==row["evidence_sha256"],
              "native runtime review evidence missing or changed")
    records={}
    for key,spec in bound["jobs"].items():
        path=r.local_file(run,key+".result.json")
        sha=r.digest(path)
        record=r.read_json(path)
        r.require(hashes.get(path.name)==sha and record["job"]==key and
                  record["plan_sha256"]==seal["plan_sha256"] and record["snapshot"]==seal["snapshot"],
                  "native runtime job identity not bound to gate")
        for name in spec["artifacts"]:
            raw=r.local_file(run,name)
            r.require(raw.is_file() and raw.stat().st_size>0 and record["artifacts"].get(name)==r.digest(raw),
                      "native runtime raw evidence absent or changed")
            hashes[name]=r.digest(raw)
        records[key]=sha
    r.require(row["records"]==records,"native runtime review must cover exact current job records")
    return True


def observe(bound,run=None,only=None):
    if bound is None:
        return None
    if bound.get("mode")=="native":
        # No fabricated live identity. Actual evidence is supplied by the
        # original project jobs and separately reviewed after execution.
        return {"status":"NATIVE_REVIEW_PENDING","contract_sha256":bound["contract_sha256"]}
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    observations={}
    owners={}
    if any("launch" in c for c in bound["components"]):
        r.require(run is not None,"owned services require a live session")
        record=r.read_json(r.local_file(run,"runtime.session.json"))
        r.require(record["contract_sha256"]==bound["contract_sha256"] and not (run/"runtime.cleanup.json").exists(),
                  "runtime session identity mismatch or closed")
        owners=record["owners"]
    for c in bound["components"]:
        if only is not None and c["id"] not in only:
            continue
        nonce=uuid.uuid4().hex
        url=c["url"]+"?challenge="+nonce
        with opener.open(urllib.request.Request(url,headers={"Accept":"application/json","Cache-Control":"no-cache"}),timeout=5) as response:
            r.require(response.status==200 and response.headers.get_content_type()=="application/json","identity response invalid")
            raw=response.read(16385)
            r.require(len(raw)<=16384,"identity response oversized")
        data=json.loads(raw)
        k.fields(data,("challenge","build","config","target","instance"),("pid",))
        r.require(data["challenge"]==nonce,"stale or fabricated static identity response")
        r.require({a:b for a,b in data.items() if a not in {"challenge","pid"}}==c["expected"],"actual runtime identity mismatch")
        if "launch" in c:
            r.require(type(data.get("pid")) is int and data["pid"]==owners.get(c["id"]),"response does not identify owned direct process")
        observations[c["id"]]={"identity_sha256":canonical(c["expected"]),"challenge_sha256":r.sha(nonce.encode())}
        if "launch" in c:
            observations[c["id"]]["pid"]=data["pid"]
    result={"status":"IDENTITY_MATCH","contract_sha256":bound["contract_sha256"],"components":observations}
    if "build_checks" in bound and only is None:
        result["build_checks"]=runtime_assets.observe(bound["build_checks"])
    return result

def validate_observations(bound,before,after):
    if bound.get("mode")=="native":
        expected={"status":"NATIVE_REVIEW_PENDING","contract_sha256":bound["contract_sha256"]}
        r.require(before==after==expected,"native runtime binding changed")
        return
    seen=set()
    for item in (before,after):
        r.require(isinstance(item,dict) and item.get("status")=="IDENTITY_MATCH" and
                  item.get("contract_sha256")==bound["contract_sha256"],"runtime evidence mismatch")
        if "build_checks" in bound:
            runtime_assets.validate_observation(bound["build_checks"],item.get("build_checks"))
        values=item["components"]
        r.require(set(values)=={c["id"] for c in bound["components"]},"missing runtime component")
        for c in bound["components"]:
            record=values[c["id"]]
            challenge=record["challenge_sha256"]
            r.require(record["identity_sha256"]==canonical(c["expected"]) and
                      isinstance(challenge,str) and k.HASH.fullmatch(challenge) and challenge not in seen,
                      "runtime observation mismatch or reused challenge")
            seen.add(challenge)
            if "launch" in c:
                r.require(type(record.get("pid")) is int and record["pid"]>0 and before["components"][c["id"]].get("pid")==record["pid"],"owned process identity changed")


def validate_completion(run,bound,jobs,hashes,root=None):
    if "data_fixture" in bound:
        r.require(root is not None,"fixture root missing")
        fixture_data.check_completion(root,run,bound["data_fixture"],bound["contract_sha256"],hashes)
    owned={c["id"] for c in bound["components"] if "launch" in c}
    if owned:
        session_path=r.local_file(run,"runtime.session.json")
        cleanup_path=r.local_file(run,"runtime.cleanup.json")
        r.require(not (run/"runtime.pending.json").exists(),"unresolved runtime session")
        session=r.read_json(session_path)
        cleanup=r.read_json(cleanup_path)
        r.require(session["contract_sha256"]==bound["contract_sha256"] and
                  cleanup["session_sha256"]==r.digest(session_path) and
                  cleanup["status"]=="DIRECT_CHILDREN_STOPPED" and
                  set(session["owners"])==owned and set(cleanup["components"])==owned,
                  "runtime cleanup record mismatch")
        for cid in owned:
            row=cleanup["components"][cid]
            r.require(row["pid"]==session["owners"][cid] and row["exited"] is True and
                      row["endpoint_closed"] is True,"owned component cleanup unconfirmed")
            name="runtime-"+cid+".log"
            log=r.local_file(run,name)
            r.require(r.digest(log)==row["log_sha256"],"runtime log changed")
            hashes[name]=row["log_sha256"]
        for key in jobs:
            record=r.read_json(r.local_file(run,key+".result.json"))
            for side in ("runtime_before","runtime_after"):
                r.require(all(record[side]["components"][cid]["pid"]==session["owners"][cid] for cid in owned),
                          "job evidence not from owned session")
        hashes[session_path.name]=r.digest(session_path)
        hashes[cleanup_path.name]=r.digest(cleanup_path)
    for seg in bound["external_segments"]:
        if seg["required_real"]:
            ev=seg["evidence"]
            record=r.read_json(r.local_file(run,ev["job"]+".result.json"))
            path=r.local_file(run,ev["artifact"])
            r.require(record["exit_code"]==0 and path.stat().st_size>0 and
                      record["artifacts"][ev["artifact"]]==r.digest(path),"required sandbox artifact unavailable")
            hashes[path.name]=r.digest(path)


def check(root,run,plan):
    bound=contract(root,run,plan)
    return bound,observe(bound,run)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=("doctor",))
    p.add_argument("--root",default=".")
    p.add_argument("--run-id",required=True)
    args=p.parse_args()
    try:
        root=k.project(args.root)
        run=r.run_directory(root,args.run_id)
        bound,out=check(root,run,r.read_json(run/"plan.json"))
        r.require(bound is not None,"runtime contract missing")
        print(json.dumps(out))
        return 0
    except (OSError,ValueError,KeyError,TypeError,AttributeError,subprocess.SubprocessError) as e:
        print(json.dumps({"status":"BLOCKED","error_type":type(e).__name__}),file=sys.stderr)
        return 2

if __name__=="__main__":
    sys.exit(main())
