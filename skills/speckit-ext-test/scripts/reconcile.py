#!/usr/bin/env python3
"""Conservative Git change inventory, impact candidates and catalog CAS publication."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import stat
import sys
import tempfile
from contextlib import contextmanager

import knowledge as k

RUNS = ".specify/verification/runs"
CATALOG = k.CATALOG
CONTRACT = re.compile(r"(?:^|/)(?:config|configs|migrations?|schema|contracts?|security|auth|permissions?|shared|common)(?:/|$)|(?:^|/)(?:application[^/]*\.(?:yml|yaml|properties)|package(?:-lock)?\.json|pnpm-lock\.yaml|yarn\.lock|pom\.xml|build\.gradle(?:\.kts)?|gradle\.lockfile|requirements[^/]*\.txt|pyproject\.toml|uv\.lock|poetry\.lock|go\.(?:mod|sum)|Dockerfile|compose[^/]*\.ya?ml|\.gitignore|\.gitattributes)$|\.sql$",re.I)
COMMIT = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")
SKIP = (RUNS+"/", ".specify/verification/cache/")
MAX_MANIFEST = 32*1024*1024


def require(ok,msg):
    if not ok:
        raise ValueError(msg)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def digest(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda:f.read(1024*1024),b""):
            h.update(b)
    return h.hexdigest()


def git(root,*args):
    return k.git(root,*args)


def identity(root):
    parts=[str(root)]
    for flag in ("--absolute-git-dir","--git-common-dir"):
        p=Path(os.fsdecode(git(root,"rev-parse",flag).strip()))
        parts.append(str((root/p).resolve() if not p.is_absolute() else p.resolve()))
    return sha(json.dumps(parts,ensure_ascii=True).encode())


def head(root):
    value=git(root,"rev-parse","HEAD").decode().strip()
    require(COMMIT.fullmatch(value),"invalid HEAD")
    return value


def safe_path(root,name):
    # Internal catalog/config may be bound; raw evidence, cache and secrets are excluded.
    if name in (CATALOG,".specify/verification/config.json", ".specify/verification/feature-index.json"):
        p=root/name
        require(p.resolve()==p,"redirected internal path")
        return p
    return k.direct(root,name)


def run_directory(root,run_id):
    p=root/RUNS/k.ident(run_id)
    require(p.resolve()==p and p.is_dir(),"expected existing direct run directory")
    return p


def local_file(run,name):
    require(isinstance(name,str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}",name),"invalid local filename")
    p=run/name
    require(p.resolve()==p,"redirected run file")
    return p


def read_json(p,maximum=MAX_MANIFEST):
    require(p.is_file() and p.stat().st_size<=maximum,"missing or oversized JSON")
    def unique(pairs):
        data={}
        for key,val in pairs:
            require(key not in data,"duplicate JSON key")
            data[key]=val
        return data
    return json.loads(p.read_text(encoding="utf-8"),object_pairs_hook=unique)


def write_new(p,value):
    with p.open("x",encoding="utf-8") as f:
        json.dump(value,f,ensure_ascii=False,indent=2)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())


def decode_names(raw):
    return [os.fsdecode(x) for x in raw.split(b"\0") if x]


def change_rows(raw):
    """Parse Git --name-status -z including exact rename/copy paths."""
    parts=decode_names(raw)
    result=[]
    i=0
    while i<len(parts):
        status=parts[i]
        i+=1
        require(bool(re.fullmatch(r"(?:[ACDMRTUXB]\d*)",status)),"unexpected Git status")
        n=2 if status[0] in "RC" else 1
        require(i+n<=len(parts),"incomplete Git change record")
        result.append((status,parts[i:i+n]))
        i+=n
    return result


def git_changes(root,base):
    changes={}
    unknown=[]
    current=head(root)
    resolved=None
    if base:
        require(isinstance(base,str) and base.strip() and not base.startswith("-"),"invalid base ref")
        try:
            resolved=git(root,"rev-parse","--verify","--end-of-options",base+"^{commit}").decode().strip()
            require(COMMIT.fullmatch(resolved),"invalid resolved base")
            p=subprocess.run(["git","-C",str(root),"merge-base","--is-ancestor",resolved,current],
                             stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=60)
            if p.returncode!=0:
                unknown.append("non-ancestor or unresolved merge history")
            rows=change_rows(git(root,"diff","--name-status","-z","--find-renames",resolved,current,"--"))
        except (ValueError,subprocess.SubprocessError):
            unknown.append("base unavailable")
            rows=[]
        layers=[("committed",rows)]
    else:
        unknown.append("no confirmed comparison base")
        layers=[]
    layers += [
        ("staged",change_rows(git(root,"diff","--cached","--name-status","-z","--find-renames","HEAD","--"))),
        ("worktree",change_rows(git(root,"diff","--name-status","-z","--find-renames","--"))),
        ("untracked",[("?",[x]) for x in decode_names(git(root,"ls-files","-z","--others","--exclude-standard"))])]
    excluded=0
    for layer,rows in layers:
        for status,paths in rows:
            for name in paths:
                if name.startswith(SKIP):
                    continue
                try:
                    safe_path(root,name)
                except (ValueError,OSError):
                    excluded+=1
                    continue
                changes.setdefault(name,[]).append({"layer":layer,"status":status})
    if excluded:
        unknown.append("sensitive, unsupported or redirected change paths omitted: "+str(excluded))
    flags=decode_names(git(root,"ls-files","-v","-z"))
    if any(not x.startswith("H ") for x in flags):
        unknown.append("hidden index flags or unsupported index state")
    if any(x.startswith("160000 ") or x.split("\t",1)[0].split()[-1]!="0"
           for x in decode_names(git(root,"ls-files","--stage","-z"))):
        unknown.append("submodule or unresolved index entries")
    return {"head":current,"base":resolved,"changes":changes,"unknown":unknown}


def manifest(root,extra=()):
    """Local snapshot: actual bytes, Git index identity, explicit nonsecret ignored inputs.
    No raw content or private paths in normal stdout. Full hashing is conservative.
    """
    initial=head(root)
    index_before=git(root,"ls-files","--stage","-z")
    flags_before=git(root,"ls-files","-v","-z")
    names=set(k.tracked_paths(root))
    names.update(extra)
    inputs={}
    omitted=0
    problems=[]
    if any(not x.startswith("H ") for x in decode_names(flags_before)):
        problems.append("hidden index flags or unsupported index")
    for name in sorted(names):
        if name.startswith(SKIP):
            continue
        try:
            p=safe_path(root,name)
            if not p.exists():
                inputs[name]="DELETED"
            elif p.is_file():
                inputs[name]=digest(p)
            else:
                raise ValueError("unsupported source")
        except (OSError,ValueError):
            omitted+=1
    if omitted:
        problems.append("sensitive/unsupported inputs omitted: "+str(omitted))
    if (head(root)!=initial or index_before!=git(root,"ls-files","--stage","-z")
            or flags_before!=git(root,"ls-files","-v","-z")
            or names!=set(k.tracked_paths(root))|set(extra)):
        raise ValueError("workspace changed during capture")
    return {"schema_version":1,"workspace":identity(root),"head":initial,
            "index_sha256":sha(index_before),"flags_sha256":sha(flags_before),
            "extra":sorted(set(extra)),"inputs":inputs,"unknown":problems}


def compare(old,new):
    require(old.get("schema_version")==new["schema_version"]==1,"unsupported baseline")
    require(old.get("workspace")==new["workspace"],"baseline belongs to a different worktree")
    require(old.get("extra")==new["extra"],"runtime input selection changed")
    a,b=old["inputs"],new["inputs"]
    rows={}
    for name in sorted(set(a)|set(b)):
        if a.get(name)!=b.get(name):
            rows[name]="added" if name not in a else "removed" if name not in b else "modified"
    unknown=list(dict.fromkeys(old["unknown"]+new["unknown"]))
    if old["index_sha256"]!=new["index_sha256"] or old["flags_sha256"]!=new["flags_sha256"]:
        unknown.append("Git index changed; inspect staged semantics")
    if old["head"]!=new["head"]:
        unknown.append("HEAD changed; inspect committed history")
    return rows,unknown


def impacted(model,paths,unknown):
    reqs,features,assets,edges=model["requirements"],model["features"],model["assets"],model["edges"]
    sources=model["sources"]
    changed=set(paths)
    source_ids={i for i,s in sources.items() if s["path"] in changed or model["source_states"][i]=="STALE"}
    mapped={s["path"] for s in sources.values()}|{a["path"] for a in assets.values()}
    unmapped=changed-mapped-{CATALOG}
    shared={p for p in changed if CONTRACT.search(p) or p in {CATALOG,".specify/verification/config.json"}}
    affected_r={i for i,r in reqs.items() if source_ids.intersection(r["source_refs"]+[r["approval_ref"],r["review_ref"]])
                or model["requirement_states"][i] in ("STALE","CONFLICT")}
    affected_a={i for i,a in assets.items() if a["path"] in changed or
                source_ids.intersection(a["assertion_refs"]+a["driver_refs"]+[a["review_ref"]]) or
                model["asset_states"][i]=="STALE"}
    direct={i for i,f in features.items() if source_ids.intersection(f["source_refs"]+[f["review_ref"]])
            or model["feature_states"][i]=="STALE"}
    for i,e in edges.items():
        if source_ids.intersection(e["source_refs"]) or model["edge_states"][i]=="STALE":
            direct.update((e["from"],e["to"]))
    # Relationships may be many-to-many, include both directions conservatively.
    changed_state=True
    affected_f=set(direct)
    while changed_state:
        before=(len(affected_r),len(affected_a),len(affected_f))
        for i,r in reqs.items():
            related={x["target"] for x in r["relations"]}
            if i in affected_r or related&affected_r:
                affected_r.add(i)
                affected_r.update(related)
        for i,f in features.items():
            if i in affected_f or set(f["requirements"])&affected_r or set(f["asset_ids"])&affected_a:
                affected_f.add(i)
                affected_r.update(f["requirements"])
                affected_a.update(f["asset_ids"])
        for i,a in assets.items():
            if i in affected_a or set(a["feature_ids"])&affected_f or set(a["requirement_ids"])&affected_r:
                affected_a.add(i)
                affected_f.update(a["feature_ids"])
                affected_r.update(a["requirement_ids"])
        for e in edges.values():
            if {e["from"],e["to"]}&affected_f:
                affected_f.update((e["from"],e["to"]))
        changed_state=before!=(len(affected_r),len(affected_a),len(affected_f))
    reasons=list(unknown)
    if unmapped:
        reasons.append("unmapped changes require classification")
    if shared:
        reasons.append("shared configuration/contract/permission/schema change")
    if any(features[i]["unknowns"] for i in affected_f) or any(
            e["unknowns"] for e in edges.values() if {e["from"],e["to"]}&affected_f):
        reasons.append("unresolved feature or dependency boundaries")
    # Stage 2 catalogs have no complete dynamic/semantic coverage certificate.
    reasons.append("catalog coverage UNKNOWN; independent scope review required")
    fallback=bool(unmapped or shared or unknown or len(reasons)>1)
    candidates=set(features) if fallback else affected_f
    active={i for i in candidates if features[i]["lifecycle"]!="RETIRED"}
    return {"status":"REVIEW_REQUIRED","coverage":"UNKNOWN",
            "changed_paths":sorted(changed),"unmapped_paths":sorted(unmapped),"shared_contract_paths":sorted(shared),
            "affected_requirements":sorted(affected_r),"affected_assets":sorted(affected_a),
            "direct_features":sorted(direct),"related_features":sorted(affected_f-direct),
            "regression_candidates":sorted(active),"core_smoke_and_exploration_required":True,
            "expand_scope":fallback,"reasons":reasons,
            "note":"Candidates only. Audit newly discovered entries and actual dependencies, include current/core/related/exploratory cases; no automatic exclusion or PASS."}


@contextmanager
def catalog_lock(root):
    directory=root/Path(CATALOG).parent
    require(directory.resolve()==directory,"redirected catalog parent")
    directory.mkdir(parents=True,exist_ok=True)
    lock=directory/".publish.lock"
    fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:
            f.write(str(os.getpid())+"\n")
            f.flush()
            os.fsync(f.fileno())
        yield directory
    finally:
        lock.unlink(missing_ok=True)


def atomic_bytes(path,data,preserve_mode=False):
    require(path.resolve()==path,"redirected destination")
    fd,name=tempfile.mkstemp(prefix=".catalog-",suffix=".tmp",dir=path.parent)
    tmp=Path(name)
    try:
        with os.fdopen(fd,"wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        if preserve_mode:
            os.chmod(tmp,stat.S_IMODE(path.stat().st_mode))
        os.replace(tmp,path)
        # Directory fsync where supported. Windows does not expose this via os.open.
        if os.name!="nt":
            dfd=os.open(path.parent,os.O_RDONLY)
            try:
                os.fsync(dfd)
            finally:
                os.close(dfd)
    finally:
        tmp.unlink(missing_ok=True)


def atomic_create(path,data):
    # Same-directory hard link provides exclusive publication of complete bytes.
    # If unsupported (e.g. filesystem policy), stop rather than partially write.
    require(path.resolve()==path,"redirected destination")
    fd,name=tempfile.mkstemp(prefix=".asset-",suffix=".tmp",dir=path.parent)
    tmp=Path(name)
    try:
        with os.fdopen(fd,"wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.link(tmp,path)
    finally:
        tmp.unlink(missing_ok=True)


def preserve_history(prior,new):
    """Keep stable IDs and old approved atomic expectations; re-locate identical text."""
    for group in ("requirements","features","assets","edges"):
        old=k.index(prior[group])
        updated=k.index(new[group])
        require(set(old)<=set(updated),"historical stable records cannot be silently removed")
    old_assets=k.index(prior["assets"])
    new_assets=k.index(new["assets"])
    for key,old in old_assets.items():
        require(old.get("lifecycle","ACTIVE")!="RETIRED" or new_assets[key].get("lifecycle","ACTIVE")=="RETIRED",
                "retired asset cannot be silently reactivated")
    # Stage 4.1 conservative guard: existing dependency identities and endpoints
    # must survive until a reviewed retirement/replacement protocol is available.
    for key,old in k.index(prior["edges"]).items():
        fresh=k.index(new["edges"])[key]
        require(all(old[x]==fresh[x] for x in ("from","to","kind")),
                "dependency identity cannot silently change")
    old_features=k.index(prior["features"])
    new_features=k.index(new["features"])
    for key,old in old_features.items():
        require(old["lifecycle"]!="RETIRED" or new_features[key]["lifecycle"]=="RETIRED",
                "retired feature cannot be silently reactivated")
    old_defects=k.index(prior.get("known_defects",[]))
    new_defects=k.index(new.get("known_defects",[]))
    require(set(old_defects)<=set(new_defects),"historical defect mapping cannot silently disappear")
    old_sources=k.index(prior["sources"])
    new_sources=k.index(new["sources"])
    for key,old in old_defects.items():
        updated=new_defects[key]
        original={(old_sources[i]["kind"],old_sources[i]["locator_sha256"]) for i in old["source_refs"]}
        current={(new_sources[i]["kind"],new_sources[i]["locator_sha256"]) for i in updated["source_refs"]}
        require(original==current,"historical defect authority cannot silently change")
        require(set(old["feature_ids"])<=set(updated["feature_ids"]),"historical defect scope cannot silently shrink")
    old_reqs=k.index(prior["requirements"])
    new_reqs=k.index(new["requirements"])
    for key,old in old_assets.items():
        fresh=new_assets[key]
        if old.get("lifecycle","ACTIVE")=="ACTIVE" and fresh.get("lifecycle","ACTIVE")=="RETIRED":
            # Only fully retired obligations and features can currently retire
            # without an executable replacement protocol. Fail closed otherwise.
            retired_scope=(bool(old["requirement_ids"]) and
                    all(new_reqs[q]["state"]=="RETIRED" for q in old["requirement_ids"]) and
                    all(new_features[f]["lifecycle"]=="RETIRED" for f in old["feature_ids"]))
            replacement=fresh.get("retirement")
            require(retired_scope or replacement is not None,
                    "active asset retirement requires explicit reviewed executable replacement or retired scope")
            require(set(old["requirement_ids"])<=set(fresh["requirement_ids"]) and
                    set(old["feature_ids"])<=set(fresh["feature_ids"]),
                    "retirement cannot erase original coverage")
        if old.get("retirement") is not None:
            require(fresh.get("retirement")==old["retirement"],
                    "historical retirement disposition cannot silently change")
    def authority(req,sources):
        return {(sources[i]["kind"],sources[i]["locator_sha256"])
                for i in req["source_refs"] if sources[i]["kind"] in k.AUTHORITY}
    for key,old in old_reqs.items():
        fresh=new_reqs[key]
        require((old["rule_key"],old["scope"])==(fresh["rule_key"],fresh["scope"]),
                "stable requirement identity changed")
        if old["state"] not in {"DRAFT","CONFLICT"}:
            require(authority(old,old_sources)==authority(fresh,new_sources),
                    "old approved expectation changed; create a new atomic revision")
            oa,na=old_sources[old["approval_ref"]],new_sources[fresh["approval_ref"]]
            require(oa["locator_sha256"]==na["locator_sha256"],
                    "historical approval changed; preserve original approved source")
            require(old["state"]!="RETIRED" or fresh["state"]=="RETIRED",
                    "retired rule cannot be silently reactivated")
            require(fresh["state"] not in {"DRAFT","CONFLICT"},"approved rule cannot lose approved status")
            require(old["state"]!="CURRENT" or fresh["state"] in {"CURRENT","RETIRED"},
                    "current rule cannot be demoted; use explicit revision")
            require({(x["kind"],x["target"]) for x in old["relations"]}<=
                    {(x["kind"],x["target"]) for x in fresh["relations"]},
                    "approved historical relationships cannot be removed")
            if fresh["state"]=="RETIRED" and old["state"]!="RETIRED":
                eligible={"CURRENT"} if old["state"]=="CURRENT" else {"CURRENT","APPROVED","PENDING_IMPLEMENTATION"}
                require(any(q["state"] in eligible and
                    any(x["target"]==key and x["kind"] in {"supersedes","retires"} for x in q["relations"])
                    for q in new_reqs.values()),"retirement requires explicit reviewed transition")


def workspace_pending(root):
    directory=root/RUNS
    require(directory.resolve()==directory,"redirected runs directory")
    if not directory.exists():
        return []
    out=[]
    for run in directory.iterdir():
        if run.is_symlink() or run.resolve()!=run:
            raise ValueError("redirected run directory requires inspection")
        if run.is_dir():
            out.extend(str(p.relative_to(directory)) for p in run.glob("asset-pending-*.json"))
    return sorted(out)


def catalog_hash(root):
    p=k.catalog_path(root,CATALOG)
    return digest(p) if p.is_file() else None


def publication_review(root,old,new,review_path,review):
    k.fields(review,("schema_version","old_sha256","candidate_sha256","reviewer","provenance","decision","evidence_path","evidence_sha256"))
    require(type(review["schema_version"]) is int and review["schema_version"]==1 and review["decision"]=="APPROVED","catalog review missing approval")
    require(review["old_sha256"]==old and review["candidate_sha256"]==new,"catalog review does not match change")
    k.label(review["reviewer"]); k.label(review["provenance"])
    evidence=k.direct(root,review["evidence_path"])
    require(evidence!=review_path and evidence.is_file() and digest(evidence)==review["evidence_sha256"],"review evidence changed or missing")
    return evidence


def publish(root,run,candidate_name,review_name,expected):
    """Explicit single-catalog CAS. No write of test files or Spec. Caller reviews actual semantics."""
    require(not (run/"freeze.json").exists() and not (run/"gate.json").exists(),"publication requires unfrozen run")
    require(not workspace_pending(root),"unresolved workspace transaction")
    candidate=local_file(run,candidate_name)
    review_path=local_file(run,review_name)
    raw=k.read_bytes(candidate)
    data=read_json(candidate,k.MAX_BYTES)
    require(candidate!=review_path,"candidate and review must be separate")
    old=None if expected=="ABSENT" else expected
    require(old is None or (isinstance(old,str) and k.HASH.fullmatch(old)),"expected prior catalog digest required")
    new=sha(raw)
    review=read_json(review_path)
    evidence=publication_review(root,old,new,review_path,review)
    model=k.validate(root,data)
    require(all(v=="SOURCE_MATCH" for v in model["source_states"].values()),"candidate contains stale source records")
    with catalog_lock(root) as directory:
        require(not (run/"freeze.json").exists() and not (run/"gate.json").exists(),"run frozen during publication")
        require(not workspace_pending(root),"unresolved workspace transaction")
        require(catalog_hash(root)==old,"catalog changed: CAS rejected")
        # Never silently drop prior stable records. Lifecycle/relations carry history.
        if old is not None:
            prior=k.read_catalog(root,CATALOG)
            preserve_history(prior,data)
        require(digest(candidate)==new and read_json(review_path)==review and digest(evidence)==review["evidence_sha256"],
                "candidate/review changed during publication")
        require(all(v=="SOURCE_MATCH" for v in k.validate(root,data)["source_states"].values()),"source changed during review")
        # Last CAS check; lock coordinates cooperating writers only.
        require(catalog_hash(root)==old,"catalog changed: CAS rejected")
        atomic_bytes(directory/"catalog.json",raw)
    return {"status":"PUBLISHED_UNVERIFIED","catalog_sha256":new,"previous_sha256":old,
            "runtime_status":"NOT_RUN","note":"Publication records reviewed candidate metadata, not approval authenticity or functional acceptance."}


def bounded(result,limit,offset):
    return {key:k.page(val,limit,offset) if isinstance(val,list) else val for key,val in result.items()}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=("capture","diff","publish"))
    p.add_argument("--root",default=".")
    p.add_argument("--run-id")
    p.add_argument("--base")
    p.add_argument("--baseline-run")
    p.add_argument("--extra",action="append",default=[])
    p.add_argument("--candidate",default="catalog.candidate.json")
    p.add_argument("--review",default="catalog.review.json")
    p.add_argument("--expected")
    p.add_argument("--limit",type=int,default=20)
    p.add_argument("--offset",type=int,default=0)
    args=p.parse_args()
    try:
        root=k.project(args.root)
        if args.action=="capture":
            run=run_directory(root,args.run_id)
            require(not (run/"freeze.json").exists(),"capture before freeze")
            for name in args.extra:
                safe_path(root,name)
            value=manifest(root,args.extra)
            write_new(local_file(run,"workspace.baseline.json"),value)
            result={"status":"CAPTURED","head":value["head"],"files":len(value["inputs"]),
                    "unknown":value["unknown"],"local_manifest":"workspace.baseline.json"}
        elif args.action=="publish":
            result=publish(root,run_directory(root,args.run_id),args.candidate,args.review,args.expected)
        else:
            delta=git_changes(root,args.base)
            paths=set(delta["changes"])
            unknown=delta["unknown"]
            if args.baseline_run:
                prior=read_json(local_file(run_directory(root,args.baseline_run),"workspace.baseline.json"))
                current=manifest(root,prior["extra"])
                changes,uncertain=compare(prior,current)
                for name in changes:
                    safe_path(root,name)
                paths.update(changes)
                unknown+=uncertain
            else:
                unknown.append("no prior byte-level baseline; ignored runtime inputs unknown")
            catalog=k.catalog_path(root,CATALOG)
            if catalog.is_file():
                result=impacted(k.validate(root,k.read_catalog(root,CATALOG)),paths,unknown)
            else:
                result={"status":"REVIEW_REQUIRED","coverage":"UNKNOWN","changed_paths":sorted(paths),
                        "expand_scope":True,"reasons":unknown+["catalog unavailable; use full source analysis"],
                        "core_smoke_and_exploration_required":True}
            result["base"]=delta["base"]
            result["head"]=delta["head"]
            result=bounded(result,args.limit,args.offset)
        print(json.dumps(result,ensure_ascii=True,indent=2))
        return 0
    except (OSError,ValueError,TypeError,KeyError,AttributeError,subprocess.SubprocessError) as e:
        print(json.dumps({"status":"BLOCKED","error_type":type(e).__name__,
                          "note":"Reconciliation unavailable; preserve prior assets and inspect locally."}),file=sys.stderr)
        return 2


if __name__=="__main__":
    sys.exit(main())
