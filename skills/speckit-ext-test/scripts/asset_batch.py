#!/usr/bin/env python3
"""Reviewed multi-file test batch with durable pending journal and explicit recovery.

No OS-level cross-file ACID. Incomplete batches block strict acceptance.
Only exact owned before/after bytes may be restored; user changes are never overwritten.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

import assets as a
import knowledge as k
import reconcile as r


def digest_or_none(p):
    r.require(p.resolve()==p,"redirected test path")
    r.require(not p.exists() or p.is_file(),"unsupported test destination")
    return r.digest(p) if p.is_file() else None


def preflight(root,run,request_name,review_name):
    r.require(not (run/"freeze.json").exists() and not (run/"gate.json").exists(),"batch requires unfrozen run")
    request_path=r.local_file(run,request_name)
    review_path=r.local_file(run,review_name)
    r.require(request_path!=review_path,"batch request and review must differ")
    request=r.read_json(request_path)
    review=r.read_json(review_path)
    k.fields(request,("schema_version","id","items"))
    k.fields(review,("schema_version","batch_sha256","reviewer","provenance","decision","reason",
                    "evidence","evidence_sha256","batch_coverage_reviewed"))
    r.require(request["schema_version"]==review["schema_version"]==1 and
              review["batch_sha256"]==r.digest(request_path) and review["batch_coverage_reviewed"] is True,
              "batch review missing exact identity or scope")
    a.review_evidence(root,run,review)
    key=k.ident(request["id"])
    items=request["items"]
    r.require(isinstance(items,list) and 2<=len(items)<=100,"batch requires 2–100 reviewed changes")
    seen_paths=set()
    seen_ids=set()
    out=[]
    catalog=r.catalog_hash(root)
    for i,item in enumerate(items):
        k.fields(item,("request","review","request_sha256","review_sha256"))
        rp=r.local_file(run,item["request"])
        vp=r.local_file(run,item["review"])
        r.require(rp!=vp and r.digest(rp)==item["request_sha256"] and r.digest(vp)==item["review_sha256"],
                  "batch item changed or request/review overlap")
        req=r.read_json(rp)
        rev=r.read_json(vp)
        r.require(rev["request_sha256"]==item["request_sha256"] and req["catalog_sha256"]==catalog,
                  "batch item not bound to request and catalog")
        dest,raw,cid=a.validate_candidate(root,run,req,rev)
        r.require(req["path"] not in seen_paths and cid not in seen_ids,"duplicate batch destination or change ID")
        seen_paths.add(req["path"])
        seen_ids.add(cid)
        r.require(not (run/("asset-change-"+cid+".json")).exists(),"asset change already recorded")
        before=k.read_bytes(dest) if dest.is_file() else None
        backup="batch-"+key+"-"+str(i)+".before" if before is not None else None
        value={"schema_version":1,"id":cid,"path":req["path"],"before_sha256":req["before_sha256"],
               "after_sha256":r.sha(raw),"request":item["request"],"request_sha256":item["request_sha256"],
               "review":item["review"],"review_sha256":item["review_sha256"],"workspace":r.identity(root),
               "obligations":req["obligations"],"status":"APPLIED_UNVERIFIED"}
        out.append({"record":value,"action":req["action"],"backup":backup,"before":before,"after":raw})
    journal={"schema_version":1,"id":key,"workspace":r.identity(root),"head":r.head(root),
             "catalog_sha256":catalog,"request":request_name,"request_sha256":r.digest(request_path),
             "review":review_name,"review_sha256":r.digest(review_path),
             "items":[{k:v for k,v in x.items() if k not in ("before","after")} for x in out]}
    return journal,out


def completion(run,journal):
    for item in journal["items"]:
        value=item["record"]
        p=r.local_file(run,"asset-change-"+value["id"]+".json")
        if p.exists():
            r.require(r.read_json(p)==value,"existing completion differs")
        else:
            r.write_new(p,value)
    result=r.local_file(run,"asset-batch-"+journal["id"]+".json")
    if result.exists():
        r.require(r.read_json(result)==journal,"batch completion differs")
    else:
        r.write_new(result,journal)
    return result


def apply(root,run,request_name,review_name):
    r.require(not r.workspace_pending(root),"unresolved workspace transaction")
    with r.catalog_lock(root):
        r.require(not r.workspace_pending(root),"unresolved workspace transaction")
        journal,items=preflight(root,run,request_name,review_name)
        key=journal["id"]
        pending=r.local_file(run,"asset-pending-batch-"+key+".json")
        r.require(not pending.exists() and not (run/("asset-batch-"+key+".json")).exists(),
                  "batch already attempted")
        # Prepare backups and journal before touching any destination.
        for item in items:
            if item["backup"]:
                backup=r.local_file(run,item["backup"])
                with backup.open("xb") as f:
                    f.write(item["before"])
                    f.flush()
                    os.fsync(f.fileno())
        r.write_new(pending,journal)
        for item in items:
            value=item["record"]
            dest=a.clean_test(root,value["path"],item["action"])
            r.require(digest_or_none(dest)==value["before_sha256"],"test changed since batch preflight")
            r.require(r.digest(r.local_file(run,value["request"]))==value["request_sha256"] and
                      r.digest(r.local_file(run,value["review"]))==value["review_sha256"],"batch item review changed")
            req=r.read_json(r.local_file(run,value["request"]))
            r.require(r.digest(r.local_file(run,req["candidate"]))==value["after_sha256"],"batch candidate changed")
            if item["action"]=="new_test":
                r.atomic_create(dest,item["after"])
            else:
                r.atomic_bytes(dest,item["after"],preserve_mode=True)
            r.require(digest_or_none(dest)==value["after_sha256"],"batch write did not match reviewed bytes")
        for item in items:
            value=item["record"]
            r.require(digest_or_none(k.direct(root,value["path"]))==value["after_sha256"],"batch changed before completion")
        result=completion(run,journal)
        pending.unlink()
    return {"status":"APPLIED_UNVERIFIED","records":len(items),"journal":result.name,"runtime_status":"NOT_RUN"}


def recover(root,run,key,review_name):
    key=k.ident(key)
    pending=r.local_file(run,"asset-pending-batch-"+key+".json")
    review_path=r.local_file(run,review_name)
    review=r.read_json(review_path)
    k.fields(review,("schema_version","pending_sha256","observed","action","reviewer","provenance",
                    "decision","reason","evidence","evidence_sha256"))
    r.require(review["schema_version"]==1 and review["action"] in {"keep","rollback"},"invalid recovery action")
    r.require(not (run/"freeze.json").exists(),"frozen run cannot recover")
    with r.catalog_lock(root):
        review_hash=r.digest(review_path)
        r.require(r.read_json(review_path)==review and r.digest(pending)==review["pending_sha256"],
                  "recovery journal or review changed")
        journal=r.read_json(pending)
        r.require(journal["schema_version"]==1 and journal["id"]==key and journal["workspace"]==r.identity(root),
                  "batch belongs to another workspace")
        a.review_evidence(root,run,review)
        for role in ("request","review"):
            r.require(r.digest(r.local_file(run,journal[role]))==journal[role+"_sha256"],"batch provenance changed")
        actual={}
        for item in journal["items"]:
            value=item["record"]
            path=value["path"]
            r.require(path not in actual,"duplicate pending destination")
            actual[path]=digest_or_none(k.direct(root,path))
            r.require(actual[path] in (value["before_sha256"],value["after_sha256"]),
                      "unknown user bytes: preserve entire batch and journal")
            if item["backup"]:
                r.require(r.digest(r.local_file(run,item["backup"]))==value["before_sha256"],"backup changed")
            for role in ("request","review"):
                r.require(r.digest(r.local_file(run,value[role]))==value[role+"_sha256"],"item provenance changed")
        r.require(actual==review["observed"],"recovery observations changed")
        if review["action"]=="keep":
            r.require(all(actual[x["record"]["path"]]==x["record"]["after_sha256"] for x in journal["items"]),
                      "cannot keep an incomplete batch; review rollback instead")
            completion(run,journal)
            status="RECOVERED_APPLIED_UNVERIFIED"
        else:
            for item in reversed(journal["items"]):
                value=item["record"]
                dest=k.direct(root,value["path"])
                observed=digest_or_none(dest)
                r.require(observed in (value["before_sha256"],value["after_sha256"]),"test changed during recovery")
                if observed!=value["before_sha256"]:
                    if item["backup"]:
                        r.atomic_bytes(dest,k.read_bytes(r.local_file(run,item["backup"])),preserve_mode=True)
                    else:
                        dest.unlink()
                r.require(digest_or_none(dest)==value["before_sha256"],"rollback bytes differ")
                done=r.local_file(run,"asset-change-"+value["id"]+".json")
                archived=r.local_file(run,"batch-"+key+"-rolledback-"+value["id"]+".json")
                if done.exists():
                    r.require(r.read_json(done)==value and not archived.exists(),"completion record differs")
                    os.replace(done,archived)
            completed=r.local_file(run,"asset-batch-"+key+".json")
            if completed.exists():
                archived=r.local_file(run,"asset-batch-"+key+".rolledback.json")
                r.require(r.read_json(completed)==journal and not archived.exists(),"batch completion differs")
                os.replace(completed,archived)
            status="RECOVERED_ROLLED_BACK"
        closed=r.local_file(run,"batch-recovery-"+key+"-"+review_hash[:16]+".json")
        outcome={"status":status,"journal":journal,"review_sha256":review_hash,"observed":actual}
        if closed.exists():
            r.require(r.read_json(closed)==outcome,"recovery record differs")
        else:
            r.write_new(closed,outcome)
        pending.unlink()
    return {"status":status,"record":closed.name,"runtime_status":"NOT_RUN"}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=("check","apply","recover"))
    p.add_argument("--root",default=".")
    p.add_argument("--run-id",required=True)
    p.add_argument("--request",default="batch.request.json")
    p.add_argument("--review",default="batch.review.json")
    p.add_argument("--batch-id")
    args=p.parse_args()
    try:
        root=k.project(args.root)
        run=r.run_directory(root,args.run_id)
        if args.action=="check":
            journal,items=preflight(root,run,args.request,args.review)
            result={"status":"REVIEW_REQUIRED","items":len(items),"id":journal["id"]}
        elif args.action=="apply":
            result=apply(root,run,args.request,args.review)
        else:
            result=recover(root,run,args.batch_id,args.review)
        print(json.dumps(result,ensure_ascii=False))
        return 0
    except (OSError,ValueError,KeyError,TypeError,AttributeError,subprocess.SubprocessError) as e:
        print("BLOCKED: "+type(e).__name__+"; inspect local journal",file=sys.stderr)
        return 2


if __name__=="__main__":
    sys.exit(main())
