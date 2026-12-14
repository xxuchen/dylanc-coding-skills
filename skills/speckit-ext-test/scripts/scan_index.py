#!/usr/bin/env python3
"""Advisory per-file discovery cache and immutable paged local snapshots.

Always re-read source bytes on refresh. Cache never authorizes scope exclusion,
knowledge approval, actual execution or PASS. No raw source text is cached.
"""
import argparse
import json
from pathlib import Path
import subprocess
import sys

import knowledge as k
import reconcile as r

CACHE=".specify/verification/cache/discovery-v1.json"
MAX=r.MAX_MANIFEST


def cache_path(root):
    p=root/CACHE
    r.require(p.resolve()==p,"redirected cache directory")
    # No implicit Git edits or shared cache. If the project has not ignored the
    # cache, use a fresh run-local snapshot without persistent cache.
    tracked=r.git(root,"ls-files","-z","--",CACHE)
    ignored=subprocess.run(["git","-C",str(root),"check-ignore","--no-index","-q",CACHE],
                           stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=False,timeout=60)
    if tracked or ignored.returncode!=0:
        return None
    return p


def context(root,roots):
    return {"schema_version":1,"workspace":r.identity(root),"parser_sha256":r.digest(Path(k.__file__).resolve()),
            "roots":sorted({k.path_name(x) for x in roots})}


def refresh(root,run,roots):
    r.require(not (run/"freeze.json").exists(),"create discovery snapshot before freeze")
    key=context(root,roots)
    cache=cache_path(root)
    prior={}
    if cache is not None and cache.is_file():
        try:
            saved=r.read_json(cache,MAX)
            if saved.get("context")==key and isinstance(saved.get("entries"),dict):
                prior=saved["entries"]
        except (ValueError,OSError,TypeError,AttributeError):
            prior={}
    current={}
    result=k.discover(root,key["roots"],prior,current)
    snapshot={"schema_version":1,"context":key,"head":r.head(root),"discovery":result}
    name=r.local_file(run,"discovery.snapshot.json")
    data=json.dumps(snapshot,ensure_ascii=False,separators=(",",":")).encode("utf-8")
    r.require(len(data)<=MAX,"discovery snapshot too large; use scoped scan or original full analysis")
    with name.open("xb") as f:
        f.write(data)
    saved=False
    if cache is not None:
        payload=json.dumps({"context":key,"entries":current},ensure_ascii=False,separators=(",",":")).encode("utf-8")
        if len(payload)<=MAX:
            cache.parent.mkdir(parents=True,exist_ok=True)
            r.atomic_bytes(cache,payload)
            saved=True
    return {"status":"DISCOVERY_ONLY","coverage":"UNKNOWN","snapshot":name.name,
            "snapshot_sha256":r.digest(name),"records":len(result["records"]),
            "counts":result["counts"],"unknown":result["unknown"],"cache":result["cache"],
            "persistent_cache_written":saved,"note":"Snapshot pages are advisory historical candidates, not current proof."}


def page(root,run,expected,limit,offset):
    name=r.local_file(run,"discovery.snapshot.json")
    r.require(r.digest(name)==expected,"snapshot digest mismatch")
    data=r.read_json(name,MAX)
    r.require(data["schema_version"]==1 and data["context"]["workspace"]==r.identity(root),
              "snapshot belongs to another workspace")
    rows=data["discovery"]["records"]
    return {"status":"SNAPSHOT_ONLY","coverage":"UNKNOWN","head":data["head"],"records":k.page(rows,limit,offset),
            "note":"No rescan performed. Refresh and inspect actual sources before accepting scope."}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=("refresh","page"))
    p.add_argument("--root",default=".")
    p.add_argument("--run-id",required=True)
    p.add_argument("--spec-root",action="append")
    p.add_argument("--sha256")
    p.add_argument("--limit",type=int,default=20)
    p.add_argument("--offset",type=int,default=0)
    args=p.parse_args()
    try:
        root=k.project(args.root)
        run=r.run_directory(root,args.run_id)
        result=refresh(root,run,args.spec_root or ["specs",".specify/bugs",".specify/memory"]) if args.action=="refresh" else page(root,run,args.sha256,args.limit,args.offset)
        print(json.dumps(result,ensure_ascii=False))
        return 0
    except (OSError,ValueError,TypeError,KeyError,AttributeError,subprocess.SubprocessError) as e:
        print("BLOCKED: "+type(e).__name__+"; use ordinary scan and broader review",file=sys.stderr)
        return 2


if __name__=="__main__":
    sys.exit(main())
