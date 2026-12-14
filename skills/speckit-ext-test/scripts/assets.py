#!/usr/bin/env python3
"""Guarded one-file test synchronization and freeze binding. No business code edits."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

import knowledge as k
import reconcile as r
import scope_contract as sc

# These are deliberately conservative indicators, not an assertion language parser.
SKIP = re.compile(r"\.\s*(?:skip|only|todo|fixme)\s*\(|@(?:Disabled|Ignore|Skip)\b|pytest\.mark\.(?:skip|xfail)|\b(?:skipTest|Assume\.assume|assumeTrue)\s*\(",re.I)
ACTIONS = {"driver_only","approved_change","correct_test","new_test"}


def require(ok,msg):
    if not ok:
        raise ValueError(msg)


def clean_test(root,path,action):
    require(k.TEST_NAME.search(path) and Path(path).suffix.lower() in k.LANGS,
            "destination must be a recognized native test source")
    p=k.direct(root,path)
    require(p.parent.is_dir(),"test parent must already exist")
    tracked=r.git(root,"ls-files","--stage","-z","--",path)
    if action=="new_test":
        require(not tracked and not p.exists() and not p.is_symlink(),"new test destination already exists")
    else:
        require(p.is_file() and tracked and
                not r.git(root,"status","--porcelain=v1","-z","--untracked-files=all","--",path),
                "existing test has user changes or is not tracked")
        flags=r.git(root,"ls-files","-v","-z","--",path)
        require(flags.startswith(b"H ") and flags.count(b"\0")==1,"unsupported test index state")
        require(tracked.startswith((b"100644 ",b"100755 ")) and tracked.count(b"\0")==1,
                "unsupported test mode")
    return p


def fragments(root,model,assets):
    out={}
    for asset in assets:
        for sid in asset["assertion_refs"]:
            s=model["sources"][sid]
            require(model["source_states"][sid]=="SOURCE_MATCH","old assertion evidence is stale")
            raw=k.source_bytes(root,s["path"],s.get("revision"))
            lines=raw.decode("utf-8").splitlines()
            if sid not in out:
                out[sid]={"path":s["path"],"fragment":"\n".join(lines[s["start_line"]-1:s["end_line"]]),"obligations":set()}
            out[sid]["obligations"].update(asset.get("assertion_obligations",{}).get(sid,asset["requirement_ids"]))
    return out


def executable_lines(text):
    """Conservative masking of multiline comments/strings. Not a language AST."""
    lines=[]
    state=None
    for line in text.splitlines():
        at_start=state is not None
        i=0
        while i<len(line):
            if state is not None:
                if state!="*/" and line[i]=="\\":
                    i+=2
                    continue
                if line.startswith(state,i):
                    i+=len(state)
                    state=None
                else:
                    i+=1
                continue
            if line.startswith("//",i) or line[i]=="#":
                break
            if line.startswith("/*",i):
                state="*/"
                i+=2
                continue
            if line.startswith('"""',i) or line.startswith("'''",i):
                state=line[i:i+3]
                i+=3
                continue
            if line[i]==chr(96):
                state=chr(96)
                i+=1
                continue
            if line[i] in ("'",'"'):
                quote=line[i]
                i+=1
                while i<len(line):
                    if line[i]=="\\":
                        i+=2
                    elif line[i]==quote:
                        i+=1
                        break
                    else:
                        i+=1
                continue
            i+=1
        lines.append(None if at_start else line.strip())
    return lines


def whole_lines(text,fragment):
    # Reject substring preservation inside comments or string prefixes. This
    # is a conservative textual check, not proof of reachability or semantics.
    a=executable_lines(text)
    b=[x.strip() for x in fragment.splitlines()]
    if not b or any(x.startswith(("//","#","/*","*","\"\"\"","'''")) for x in b):
        return 0
    return sum(a[i:i+len(b)]==b for i in range(len(a)-len(b)+1))


def assertion_guard(root,model,relevant,path,previous,text,action,proposed,review):
    old=fragments(root,model,relevant)
    changed={}
    for sid,item in old.items():
        if item["path"]!=path:
            continue
        frag=item["fragment"]
        if whole_lines(text,frag)<max(1,whole_lines(previous,frag)):
            changed[sid]=item
    require(action!="driver_only" or not changed,"driver update changes protected whole assertion lines")
    records=review.get("assertion_changes",[])
    require(isinstance(records,list),"assertion changes must be explicit list")
    seen=set()
    for row in records:
        k.fields(row,("source_id","old_obligations","new_obligations","new_start_line","new_end_line","reason"))
        sid=row["source_id"]
        require(sid in changed and sid not in seen,"unmatched or duplicate changed assertion")
        seen.add(sid)
        old_ids=k.refs(row["old_obligations"],changed[sid]["obligations"],True)
        new_ids=k.refs(row["new_obligations"],proposed,True)
        # The asset index may cover several obligations; a changed assertion
        # cannot claim fewer without an explicit per-assertion mapping.
        require(old_ids==changed[sid]["obligations"],"ambiguous old assertion obligations; split indexed assertions first")
        if action=="approved_change":
            require(all(q not in proposed and any(transition(model,q,n) for n in new_ids) for q in old_ids),
                    "unchanged obligation assertion cannot be altered by approved change")
            require(all(any(transition(model,q,n) for q in old_ids) for n in new_ids),
                    "new assertion obligation lacks approved predecessor")
        elif action=="correct_test":
            require(old_ids==new_ids,"correction must preserve exact obligation mapping")
        else:
            raise ValueError("assertion change not allowed in this action")
        start,end=row["new_start_line"],row["new_end_line"]
        lines=text.splitlines()
        require(type(start) is int and type(end) is int and 1<=start<=end<=len(lines),"invalid replacement assertion locator")
        replacement="\n".join(lines[start-1:end])
        require(bool(replacement.strip()) and whole_lines(text,replacement)>0,"replacement assertion is empty or commented")
        k.label(row["reason"],1000)
    require(seen==set(changed),"every changed assertion requires reviewed old/new obligation mapping")
    if action=="approved_change":
        old_ids={q for a in relevant for q in a["requirement_ids"]}
        declared_replaced={q for row in records for q in row["old_obligations"]}
        require(old_ids-proposed<=declared_replaced,"replaced obligation lacks updated indexed assertion")
    # Native/runtime and semantic review remains mandatory; text cannot prove
    # assertion reachability, execution or sensitivity to injected faults.



def transition(model,old,new):
    """Only an explicit same-rule approved replacement chain can justify expected changes."""
    todo=[new]
    visited=set()
    while todo:
        key=todo.pop()
        if key in visited:
            continue
        visited.add(key)
        if key==old:
            return True
        req=model["requirements"][key]
        if req["state"] not in {"CURRENT","APPROVED","PENDING_IMPLEMENTATION"}:
            continue
        if model["requirement_states"][key]=="STALE":
            continue
        todo.extend(x["target"] for x in req["relations"] if x["kind"]=="supersedes")
    return False


def review_evidence(root,run,review):
    k.label(review["reviewer"])
    k.label(review["provenance"])
    k.label(review["reason"],1000)
    require(review["decision"]=="APPROVED","independent change review not approved")
    evidence=r.local_file(run,review["evidence"])
    require(evidence.is_file() and evidence.stat().st_size>0 and r.digest(evidence)==review["evidence_sha256"],
            "missing or changed independent review evidence")
    return evidence


def validate_candidate(root,run,request,review):
    k.fields(request,("schema_version","id","path","action","baseline_run","before_sha256",
                      "candidate","candidate_sha256","catalog_sha256","scope","obligations"))
    require(type(request["schema_version"]) is int and request["schema_version"]==1,"unsupported asset request")
    key=k.ident(request["id"])
    action=request["action"]
    require(action in ACTIONS,"unsupported asset change action")
    path=request["path"]
    destination=clean_test(root,path,action)
    baseline=r.read_json(r.local_file(r.run_directory(root,request["baseline_run"]),"workspace.baseline.json"))
    require(baseline["schema_version"]==1 and baseline["workspace"]==r.identity(root)
            and baseline["head"]==r.head(root),"asset baseline not from current checkout and HEAD")
    old=request["before_sha256"]
    actual=r.digest(destination) if destination.is_file() else None
    require(old==actual and (action=="new_test" or baseline["inputs"].get(path)==old),
            "asset bytes differ from captured baseline")
    if action=="new_test":
        require(path not in baseline["inputs"] and old is None,"new asset was present in baseline")
    candidate=r.local_file(run,request["candidate"])
    raw=k.read_bytes(candidate)
    require(r.sha(raw)==request["candidate_sha256"],"candidate bytes differ")
    text=raw.decode("utf-8")
    require(bool(text.strip()),"empty candidate")
    previous=k.read_bytes(destination).decode("utf-8") if destination.is_file() else ""
    require(not SKIP.search(text),"candidate contains skip/only/disabled indicator; manual independent review required")
    # Catch obvious constant-dead guards. This is deliberately conservative,
    # not a proof of reachability for arbitrary native languages.
    dead = re.compile(r"\b(?:if|while)\s*(?:\(\s*(?:false|False|0)\s*\)|(?:False|0)\s*:)")
    require(len(dead.findall(text))<=len(dead.findall(previous)),
            "candidate introduces constant-dead control flow; independent semantic validation required")
    require(r.catalog_hash(root)==request["catalog_sha256"] and request["catalog_sha256"] is not None,
            "catalog changed or missing")
    data=k.read_catalog(root,k.CATALOG)
    model=k.validate(root,data)
    relevant=[a for a in model["assets"].values() if a.get("lifecycle","ACTIVE")=="ACTIVE" and (a["path"]==path or
              any(model["sources"][sid]["path"]==path for sid in a["assertion_refs"]+a["driver_refs"]))]
    old_ids={q for a in relevant for q in a["requirement_ids"]}
    proposed=k.refs(request["obligations"],set(model["requirements"]),True)
    eff=k.effective(model,k.label(request["scope"],128),"target")
    require(eff["status"]!="BLOCKED" and proposed<=set(eff["effective_candidates"]),
            "proposed obligations lack effective approved candidates")
    for q in proposed:
        require(model["requirement_states"][q]!="STALE","proposed obligation source stale")
    if action!="new_test":
        require(relevant and old_ids,"existing test has no indexed business assertions; manual independent analysis needed")
    if action in {"driver_only","correct_test"}:
        require(old_ids==proposed,"existing obligation coverage must be retained")
    if action=="approved_change":
        require(bool(old_ids-proposed),"approved change must replace an existing obligation")
        require(all(q in proposed or any(transition(model,q,n) for n in proposed) for q in old_ids),
                "old obligation removed without explicit approved replacement")
    k.fields(review,("schema_version","request_sha256","reviewer","provenance","decision","reason",
                     "evidence","evidence_sha256","assertions_reviewed","coverage_reviewed","operation_reviewed"),("assertion_changes",))
    assertion_guard(root,model,relevant,path,previous,text,action,proposed,review)
    require(type(review["schema_version"]) is int and review["schema_version"]==1,"unsupported asset review")
    require(all(review[x] is True for x in ("assertions_reviewed","coverage_reviewed","operation_reviewed")),
            "independent semantic review incomplete")
    evidence=review_evidence(root,run,review)
    require(evidence!=candidate,"candidate is not review evidence")
    return destination,raw,key


def apply(root,run,request_name,review_name):
    require(not (run/"freeze.json").exists() and not (run/"gate.json").exists(),"asset sync requires unfrozen run")
    require(not sc.all_pending(root),"unresolved workspace transaction")
    request_path=r.local_file(run,request_name)
    review_path=r.local_file(run,review_name)
    require(request_path!=review_path,"request/review must be separate")
    request=r.read_json(request_path)
    review=r.read_json(review_path)
    request_hash=r.digest(request_path)
    review_hash=r.digest(review_path)
    require(review["request_sha256"]==request_hash,"review does not bind exact request")
    dest,raw,key=validate_candidate(root,run,request,review)
    record=r.local_file(run,"asset-change-"+key+".json")
    require(not record.exists(),"asset change already attempted")
    # Same cooperating writer lock as catalog publication. A pending record survives interruption.
    with r.catalog_lock(root):
        require(not (run/"freeze.json").exists() and not (run/"gate.json").exists(),"run frozen during asset sync")
        require(not sc.all_pending(root),"unresolved workspace transaction")
        require(r.digest(request_path)==request_hash and r.digest(review_path)==review_hash,"request or review changed")
        dest,raw,key=validate_candidate(root,run,request,review)
        require(not record.exists(),"asset change already attempted")
        pending=r.local_file(run,"asset-pending-"+key+".json")
        require(not pending.exists(),"previous attempt pending; inspect actual file, never auto-retry")
        value={"schema_version":1,"id":key,"path":request["path"],"before_sha256":request["before_sha256"],
               "after_sha256":r.sha(raw),"request":request_name,"request_sha256":request_hash,
               "review":review_name,"review_sha256":review_hash,"workspace":r.identity(root),
               "obligations":request["obligations"],"status":"APPLIED_UNVERIFIED"}
        r.write_new(pending,value)
        # Last compare against current worktree. A noncooperating editor can still race.
        clean_test(root,request["path"],request["action"])
        require((r.digest(dest) if dest.is_file() else None)==request["before_sha256"],"test changed")
        if request["action"]=="new_test":
            r.atomic_create(dest,raw)
        else:
            r.atomic_bytes(dest,raw,preserve_mode=True)
        require(r.digest(dest)==value["after_sha256"],"applied bytes differ")
        r.write_new(record,value)
        pending.unlink()
    return {"status":"APPLIED_UNVERIFIED","id":key,"record":record.name,
            "note":"Actual tests and renewed catalog mapping are required before acceptance. Preserve prior evidence."}


def recover(root,run,key,review_name):
    """Close an interrupted single-file journal only when actual bytes are known.
    Never overwrite user data or declare verification success.
    """
    key=k.ident(key)
    pending=r.local_file(run,"asset-pending-"+key+".json")
    record=r.local_file(run,"asset-change-"+key+".json")
    review_path=r.local_file(run,review_name)
    review=r.read_json(review_path)
    k.fields(review,("schema_version","pending_sha256","observed_sha256","reviewer","provenance",
                    "decision","reason","evidence","evidence_sha256"))
    require(review["schema_version"]==1,"unsupported recovery review")
    require(not (run/"freeze.json").exists(),"cannot recover frozen run")
    review_hash=r.digest(review_path)
    with r.catalog_lock(root):
        require(r.digest(review_path)==review_hash and r.digest(pending)==review["pending_sha256"],
                "recovery review or journal changed")
        value=r.read_json(pending)
        require(value["schema_version"]==1 and value["id"]==key and value["workspace"]==r.identity(root),
                "pending belongs to different workspace")
        ev=review_evidence(root,run,review)
        require(ev!=review_path,"recovery evidence must be separate")
        path=k.direct(root,value["path"])
        actual=r.digest(path) if path.is_file() else None
        require(actual==review["observed_sha256"],"reviewed recovery bytes changed")
        require(actual in (value["before_sha256"],value["after_sha256"]),"unknown user modification; preserve journal and file")
        for field in ("request","review"):
            require(r.digest(r.local_file(run,value[field]))==value[field+"_sha256"],"pending provenance changed")
        if actual==value["after_sha256"]:
            if record.exists():
                require(r.read_json(record)==value,"existing completion differs")
            else:
                r.write_new(record,value)
            status="RECOVERED_APPLIED_UNVERIFIED"
        else:
            require(not record.exists(),"completed record contradicts before bytes")
            status="RECOVERED_NOT_APPLIED"
        result={"status":status,"pending":value,"pending_sha256":review["pending_sha256"],
                "observed_sha256":actual,"review":review_name,"review_sha256":review_hash,
                "evidence_sha256":review["evidence_sha256"]}
        closed=r.local_file(run,"asset-recovery-"+key+".json")
        if closed.exists():
            require(r.read_json(closed)==result,"previous recovery differs")
        else:
            r.write_new(closed,result)
        pending.unlink()
    return {"status":status,"record":closed.name,"runtime_status":"NOT_RUN"}


def binding(root,run,plan,*,reuse=False):
    """Bind explicit catalog and ignored nonsecret inputs before freeze, or legacy no-catalog plan."""
    actual=r.catalog_hash(root)
    spec=plan.get("knowledge_binding")
    pending=sc.all_pending(root)
    require(not pending,"unfinished workspace asset synchronization; inspect before freeze")
    require(not (root/Path(k.CATALOG).parent/".publish.lock").exists(),"workspace publication in progress or interrupted")
    records=sorted(p.name for p in run.glob("asset-change-*.json"))
    if spec is None:
        require(actual is None and not records,"catalog or synchronized assets require explicit knowledge_binding")
        # A tracked prior catalog cannot be deleted to bypass the binding.
        if sc.base_blob(root,r.head(root),k.CATALOG) is not None:
            raise ValueError("managed catalog missing from worktree")
        if isinstance(plan.get("baseline"),str):
            baseline=plan["baseline"]
            if baseline and not baseline.startswith("-"):
                try:
                    commit=r.git(root,"rev-parse","--verify","--end-of-options",baseline+"^{commit}").decode().strip()
                except (ValueError,subprocess.SubprocessError):
                    commit=None
                if commit and sc.previous_catalog(root,commit) is not None:
                    raise ValueError("managed baseline catalog missing")
        return None
    k.fields(spec,("schema_version","mode","catalog_sha256","scope","view","feature_ids","requirement_ids",
                   "review","review_sha256","extra_inputs","asset_records"),("baseline_run",))
    require(type(spec["schema_version"]) is int and spec["schema_version"]==1,"unsupported knowledge binding")
    require(spec["mode"] in {"catalog","full_analysis"} and spec["view"] in {"current","target"},"invalid knowledge mode")
    require(spec["catalog_sha256"]==actual,"catalog changed since scope review")
    scope=k.label(spec["scope"],128)
    require(isinstance(spec["feature_ids"],list) and isinstance(spec["requirement_ids"],list),"scope IDs must be arrays")
    for key in spec["feature_ids"]+spec["requirement_ids"]:
        k.ident(key)
    require(len(set(spec["feature_ids"]))==len(spec["feature_ids"]) and
            len(set(spec["requirement_ids"]))==len(spec["requirement_ids"]),"duplicate scope ID")
    review_path=r.local_file(run,spec["review"])
    require(review_path.is_file() and r.digest(review_path)==spec["review_sha256"],"scope review changed")
    review=r.read_json(review_path)
    k.fields(review,("schema_version","decision","reviewer","provenance","scope","view","feature_ids","requirement_ids",
                     "catalog_sha256","mode","unknowns_reviewed","scope_complete","reason","evidence","evidence_sha256",
                     "extra_inputs","extra_input_sha256","asset_records","scope_facts_sha256","test_change_reviews"),("baseline_run",))
    require(type(review["schema_version"]) is int and review["schema_version"]==1
            and review["unknowns_reviewed"] is True and review["scope_complete"] is True,"scope review incomplete")
    for name in ("scope","view","feature_ids","requirement_ids","catalog_sha256","mode","extra_inputs","asset_records"):
        require(review[name]==spec[name],"scope review does not bind "+name)
    require(review.get("baseline_run")==spec.get("baseline_run"),"review baseline manifest mismatch")
    scope_evidence=review_evidence(root,run,review)
    require(scope_evidence!=review_path,"scope review evidence must be separate")
    require(set(spec["requirement_ids"])<=set(plan["requirements"]),"catalog obligation missing from frozen plan")
    source_inputs={}
    archived={}
    model=None
    if actual is not None:
        model=k.validate(root,k.read_catalog(root,k.CATALOG))
        eff=k.effective(model,scope,spec["view"])
        fs=k.refs(spec["feature_ids"],set(model["features"]),spec["mode"]=="catalog")
        reqs=k.refs(spec["requirement_ids"],set(model["requirements"]),spec["mode"]=="catalog")
        # Scope contract validates each relevant scope (including cross-module obligations).
        ids=set()
        for q in reqs:
            req=model["requirements"][q]
            require(model["requirement_states"][q]!="STALE" and req["state"] not in {"DRAFT","CONFLICT","RETIRED"},
                    "selected obligation stale or ineligible")
            ids.update(req["source_refs"]+[req["approval_ref"],req["review_ref"]])
        for f in fs:
            item=model["features"][f]
            require(item["lifecycle"]!="RETIRED" and model["feature_states"][f]!="STALE","selected feature stale or retired")
            require(item["lifecycle"]!="LEGACY_UNSPECIFIED" or spec["mode"]=="full_analysis",
                    "legacy feature requires full independent analysis")
            ids.update(item["source_refs"]+[item["review_ref"]])
            for a in item["asset_ids"]:
                asset=model["assets"][a]
                if asset.get("lifecycle","ACTIVE")!="ACTIVE":
                    continue
                require(model["asset_states"][a]!="STALE","selected asset stale")
                ids.update(asset["assertion_refs"]+asset["driver_refs"]+[asset["review_ref"]])
        for e in model["edges"].values():
            if {e["from"],e["to"]}&fs:
                ids.update(e["source_refs"])
        for i in ids-{None}:
            require(model["source_states"][i]=="SOURCE_MATCH","bound source stale")
            s=model["sources"][i]
            if s.get("revision"):
                archived[i]={"revision":s["revision"],"path":s["path"],"sha256":s["sha256"]}
            else:
                require(s["path"] not in source_inputs or source_inputs[s["path"]]==s["sha256"],"source hash conflict")
                source_inputs[s["path"]]=s["sha256"]
    else:
        require(spec["mode"]=="full_analysis" and not spec["feature_ids"] and not spec["requirement_ids"],
                "missing catalog cannot support catalog mode")
    require(isinstance(spec["extra_inputs"],list) and len(set(spec["extra_inputs"]))==len(spec["extra_inputs"]),
            "extra input paths must be unique")
    require(isinstance(review["extra_input_sha256"],dict) and
            set(review["extra_input_sha256"])==set(spec["extra_inputs"]),"extra inputs need reviewed byte identities")
    for name in spec["extra_inputs"]:
        p=r.safe_path(root,name)
        require(p.is_file(),"extra runtime input missing")
        current=r.digest(p)
        require(review["extra_input_sha256"][name]==current,"reviewed extra runtime input changed")
        require(name not in source_inputs or source_inputs[name]==current,"bound source changed")
        source_inputs[name]=current
    require(isinstance(spec["asset_records"],list) and sorted(spec["asset_records"])==records,
            "every applied asset record must be bound")
    record_hashes={}
    for name in records:
        p=r.local_file(run,name)
        value=r.read_json(p)
        require(value["schema_version"]==1 and value["status"]=="APPLIED_UNVERIFIED"
                and value["workspace"]==r.identity(root),"asset record identity mismatch")
        require(r.digest(k.direct(root,value["path"]))==value["after_sha256"],"applied test changed")
        for role in ("request","review"):
            record=r.local_file(run,value[role])
            require(r.digest(record)==value[role+"_sha256"],"asset provenance changed")
        request=r.read_json(r.local_file(run,value["request"]))
        asset_review=r.read_json(r.local_file(run,value["review"]))
        require(asset_review["request_sha256"]==value["request_sha256"],"asset review binding mismatch")
        ev=review_evidence(root,run,asset_review)
        require(request["path"]==value["path"] and request["candidate_sha256"]==value["after_sha256"]
                and request["obligations"]==value["obligations"],"asset record differs from request")
        require(set(value["obligations"])<=set(plan["requirements"]),"changed test obligations missing from plan")
        require(actual is not None,"updated test requires a catalog")
        mapped=set().union(*(set(a["requirement_ids"]) for a in model["assets"].values()
                if a["path"]==value["path"] and model["asset_states"][a["id"]]!="STALE"))
        require(set(value["obligations"])<=mapped,"updated test catalog mapping missing or stale")
        source_inputs[value["path"]]=value["after_sha256"]
        record_hashes[name]=r.digest(p)
        record_hashes[value["request"]]=value["request_sha256"]
        record_hashes[value["review"]]=value["review_sha256"]
        record_hashes[ev.name]=r.digest(ev)
    contract=sc.validate(root,run,plan,spec,review,model,reuse=reuse)
    # Verify all byte inputs including ignored paths. No actual environment identity is implied.
    for name,expected in source_inputs.items():
        require(r.digest(r.safe_path(root,name))==expected,"knowledge/extra source changed")
    return {"schema_version":1,"workspace":r.identity(root),"catalog_sha256":actual,
            "mode":spec["mode"],"scope":scope,"view":spec["view"],"sources":source_inputs,
            "review_sha256":spec["review_sha256"],"review_evidence_sha256":r.digest(scope_evidence),"asset_records":record_hashes,
            "scope_contract":contract,"archived_sources":archived}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=("check","apply","binding","recover"))
    p.add_argument("--root",default=".")
    p.add_argument("--run-id",required=True)
    p.add_argument("--request",default="asset.request.json")
    p.add_argument("--review",default="asset.review.json")
    p.add_argument("--change-id")
    args=p.parse_args()
    try:
        root=k.project(args.root)
        run=r.run_directory(root,args.run_id)
        if args.action=="binding":
            result={"status":"REVIEW_REQUIRED","binding":binding(root,run,r.read_json(run/"plan.json"))}
        elif args.action=="apply":
            result=apply(root,run,args.request,args.review)
        elif args.action=="recover":
            result=recover(root,run,args.change_id,args.review)
        else:
            request=r.local_file(run,args.request)
            review=r.read_json(r.local_file(run,args.review))
            require(review["request_sha256"]==r.digest(request),"review does not bind request")
            validate_candidate(root,run,r.read_json(request),review)
            result={"status":"CANDIDATE_CHECKED_NOT_APPLIED","note":"Structural checks only; independent review and real testing required."}
        print(json.dumps(result,ensure_ascii=False,indent=2))
        return 0
    except (OSError,ValueError,TypeError,KeyError,AttributeError,subprocess.SubprocessError) as e:
        print(json.dumps({"status":"BLOCKED","error_type":type(e).__name__,
                          "note":"Asset synchronization unavailable; preserve prior tests and inspect local inputs."}),file=sys.stderr)
        return 2


if __name__=="__main__":
    sys.exit(main())
