#!/usr/bin/env python3
"""Advisory, read-only Spec and feature catalog. No approval or acceptance is generated."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys

# Shared by the CLI entry points. Leave unrelated library importers untouched.
def check_cli_host():
    if os.environ.get("CLAUDECODE") != "1":
        return
    entry = getattr(sys.modules.get("__main__"), "__file__", None)
    if not entry or Path(entry).resolve().parent != Path(__file__).resolve().parent:
        return
    print(json.dumps({"status": "BLOCKED", "reason": "unsupported_host"}), file=sys.stderr)
    raise SystemExit(2)


check_cli_host()

CATALOG = ".specify/verification/knowledge/catalog.json"
MAX_BYTES = 2 * 1024 * 1024
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")
HASH = re.compile(r"[0-9a-f]{64}")
KINDS = {"spec", "contract", "constitution", "history", "approval", "review",
         "design", "task", "implementation", "test", "observation", "policy"}
AUTHORITY = {"spec", "contract", "constitution", "history", "policy"}
STATES = {"DRAFT", "APPROVED", "PENDING_IMPLEMENTATION", "CURRENT", "RETIRED", "CONFLICT"}
ENTRY_KINDS = {"page", "api", "cli", "schedule", "message", "module"}
SENSITIVE = re.compile(r"(^|/)(\.env(?:\.[^/]*)?|secrets?|credentials?|\.git)(/|$)|\.(pem|p12|pfx|key|jks)$", re.I)
PATTERNS = {
    "page": r"(@(?:Get|Request)Mapping\b.*(?:view|page)|\b(?:createRouter|RouterModule|Route::get)\b|(?:^|\s)path\s*:\s*['\"]|<Route\b)",
    "api": r"@(?:Get|Post|Put|Delete|Patch|Request)Mapping\b|@\w+\.(?:get|post|put|patch|delete|route)\s*\(|\b(?:app|router)\.(?:get|post|put|patch|delete|route)\s*\(|\bRoute::(?:get|post|put|delete)\b",
    "cli": r"\b(?:ArgumentParser|CommandLineRunner|ApplicationRunner|cobra\.Command|commander\.program)\b|if\s+__name__\s*==\s*['\"]__main__",
    "schedule": r"@(?:Scheduled|Schedule|Cron)\b|\b(?:cron\.schedule|schedule\.every|Celery\.beat)\b",
    "message": r"@(?:KafkaListener|RabbitListener|JmsListener|PulsarListener|MessageMapping)\b|\b(?:consume|subscribe)\s*\(",
}
PATTERNS = {k: re.compile(v, re.I) for k, v in PATTERNS.items()}
LANGS = {".java", ".kt", ".py", ".ts", ".tsx", ".js", ".jsx", ".vue", ".cs", ".go", ".rb", ".php", ".rs"}
MODULES = {"pom.xml", "build.gradle", "build.gradle.kts", "package.json", "pyproject.toml",
           "Cargo.toml", "go.mod", "composer.json", "Gemfile"}
TEST_NAME = re.compile(r"(^|/)(tests?|__tests__|e2e|spec)(/|$)|(?:[._-](?:spec|test)\.[^.]+|(?:Test|Tests|IT)\.java$|(^|/)test_[^/]+\.py$)", re.I)


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def ident(value):
    require(isinstance(value, str) and ID.fullmatch(value), "invalid stable identifier")
    return value


def label(value, maximum=300):
    require(isinstance(value, str) and bool(value.strip()) and len(value) <= maximum
            and not any(ord(c) < 32 for c in value), "invalid bounded metadata")
    return value


def path_name(value):
    require(isinstance(value,str) and value and len(value)<=1024 and "\\" not in value
            and ":" not in value and not any(ord(c)<32 for c in value), "invalid relative path")
    p=PurePosixPath(value)
    require(not p.is_absolute() and p.as_posix()==value and
            not any(x in ("..",".") for x in p.parts), "unsafe relative path")
    require(not SENSITIVE.search(value) and not value.startswith(".specify/verification/"),
            "sensitive or verification-internal source is excluded")
    return value


def direct(root, value):
    p = root / path_name(value)
    require(p.resolve()==p and p.is_relative_to(root), "redirected source path")
    return p


def git(root,*args):
    p=subprocess.run(["git","-C",str(root),*args],stdout=subprocess.PIPE,
                     stderr=subprocess.PIPE,timeout=60,check=False)
    require(p.returncode==0,"Git discovery failed: "+args[0])
    return p.stdout


def project(root):
    root=Path(root).resolve(strict=True)
    require(Path(os.fsdecode(git(root,"rev-parse","--show-toplevel").strip())).resolve()==root,
            "root must be exact Git checkout")
    return root


def tracked_paths(root):
    values=git(root,"ls-files","-z","--cached","--others","--exclude-standard").split(b"\0")
    return sorted({os.fsdecode(x) for x in values if x})


def read_bytes(p):
    require(p.is_file() and p.stat().st_size <= MAX_BYTES,"missing or oversized source")
    with p.open("rb") as f:
        data=f.read(MAX_BYTES+1)
    require(len(data)<=MAX_BYTES,"oversized source")
    return data


def hash_bytes(data):
    return hashlib.sha256(data).hexdigest()


def source_bytes(root,path,revision=None):
    path_name(path)
    if revision is None:
        return read_bytes(direct(root,path))
    require(isinstance(revision,str) and re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?",revision),
            "historical locator needs full immutable commit")
    require(git(root,"cat-file","-t",revision).strip()==b"commit","historical locator must be a commit")
    entry=git(root,"ls-tree","-z",revision,"--",path).rstrip(b"\0")
    require(entry and b"\0" not in entry,"historical blob missing or ambiguous")
    meta,name=entry.split(b"\t",1)
    mode,kind,oid=meta.split()
    require(os.fsdecode(name)==path and mode in (b"100644",b"100755") and kind==b"blob",
            "historical locator must refer to regular file")
    obj=oid.decode("ascii")
    require(int(git(root,"cat-file","-s",obj))<=MAX_BYTES,"oversized historical source")
    raw=git(root,"cat-file","blob",obj)
    require(len(raw)<=MAX_BYTES,"oversized historical source")
    return raw


def fingerprint(root,path,start,end,revision=None):
    require(type(start) is int and type(end) is int and 1<=start<=end,"invalid line locator")
    raw=source_bytes(root,path,revision)
    lines=raw.decode("utf-8").splitlines()
    require(end<=len(lines),"locator outside file")
    fragment="\n".join(lines[start-1:end])
    require(bool(fragment.strip()),"empty locator")
    return {"sha256":hash_bytes(raw),"locator_sha256":hash_bytes(fragment.encode("utf-8"))}


def fields(row, required, optional=()):
    require(isinstance(row,dict) and set(required)<=set(row) and
            set(row)<=set(required)|set(optional),"unexpected or missing catalog fields")


def index(rows):
    require(isinstance(rows,list),"catalog collection must be array")
    out={}
    for r in rows:
        require(isinstance(r,dict),"invalid record")
        key=ident(r.get("id"))
        require(key not in out,"duplicate record ID: "+key)
        out[key]=r
    return out


def refs(values, allowed, required=False):
    require(isinstance(values,list),"references must be array")
    for v in values:
        ident(v)
    require(len(set(values))==len(values) and set(values)<=allowed and
            (not required or bool(values)),"missing, duplicate or unknown reference")
    return set(values)


def labels(values):
    require(isinstance(values,list),"metadata list expected")
    for x in values:
        label(x)


def source_states(root,sources):
    states={}
    previous_path, raw_hash, lines = None, None, None
    # Group by path, reading each referenced source only once per invocation.
    for key,s in sorted(sources.items(), key=lambda item: (str(item[1].get("path","")),str(item[1].get("revision","")))):
        fields(s,("id","kind","path","start_line","end_line","sha256","locator_sha256"),("revision",))
        require(s["kind"] in KINDS,"unsupported source kind")
        path_name(s["path"])
        require(all(isinstance(s[k],str) and HASH.fullmatch(s[k]) for k in ("sha256","locator_sha256")),
                "invalid source digest")
        require(type(s["start_line"]) is int and type(s["end_line"]) is int and 1<=s["start_line"]<=s["end_line"],
                "invalid source locator")
        try:
            key_path=(s["path"],s.get("revision"))
            if previous_path != key_path:
                previous_path, raw_hash, lines = key_path, None, None
                raw = source_bytes(root,s["path"],s.get("revision"))
                lines = raw.decode("utf-8").splitlines()
                raw_hash = hash_bytes(raw)
            require(lines is not None and s["end_line"]<=len(lines),"locator outside current file")
            fragment="\n".join(lines[s["start_line"]-1:s["end_line"]])
            states[key]="SOURCE_MATCH" if (bool(fragment.strip()) and
                raw_hash==s["sha256"] and hash_bytes(fragment.encode("utf-8"))==s["locator_sha256"]) else "STALE"
        except (OSError,ValueError,UnicodeError):
            states[key]="STALE"
    return states


def checked_source(key,sources,kind):
    require(key in sources and sources[key]["kind"] in kind,"wrong source authority: "+str(key))
    return key


def acyclic(graph):
    # Iterative topological check (no recursion limit for large catalogs).
    pending={k:len(v) for k,v in graph.items()}
    reverse={k:[] for k in graph}
    for a,targets in graph.items():
        for b in targets:
            reverse[b].append(a)
    ready=[k for k,v in pending.items() if not v]
    seen=0
    while ready:
        k=ready.pop()
        seen+=1
        for a in reverse[k]:
            pending[a]-=1
            if not pending[a]:
                ready.append(a)
    require(seen==len(graph),"cyclic lifecycle or requirement relation")


def validate(root,data):
    fields(data,("schema_version","sources","requirements","features","edges","assets"),("known_defects",))
    require(type(data["schema_version"]) is int and data["schema_version"]==1,"unsupported catalog version")
    sources,reqs,features,edges,assets=(index(data[k]) for k in ("sources","requirements","features","edges","assets"))
    sk,rk,fk,ak=set(sources),set(reqs),set(features),set(assets)
    states=source_states(root,sources)
    req_graph={k:set() for k in reqs}
    feature_graph={k:set() for k in features}
    for k,r in reqs.items():
        fields(r,("id","rule_key","scope","state","source_refs","approval_ref","review_ref","relations"))
        ident(r["rule_key"])
        label(r["scope"],128)
        require(r["state"] in STATES,"unknown requirement state")
        basis=refs(r["source_refs"],sk,True)
        if r["state"] not in ("DRAFT","CONFLICT"):
            require(any(sources[x]["kind"] in AUTHORITY for x in basis),"approved obligation needs authority source")
            checked_source(r["approval_ref"],sources,{"approval","contract"})
            checked_source(r["review_ref"],sources,{"review"})
            approval,review=sources[r["approval_ref"]],sources[r["review_ref"]]
            require(r["approval_ref"]!=r["review_ref"],"review and approval must be distinct")
            require((root/approval["path"])!=(root/review["path"]) or
                    approval["end_line"]<review["start_line"] or review["end_line"]<approval["start_line"],
                    "approval and review locators must not overlap")
        else:
            for key,kind in (("approval_ref",{"approval","contract"}),("review_ref",{"review"})):
                if r[key] is not None:
                    checked_source(r[key],sources,kind)
        require(isinstance(r["relations"],list),"relations must be array")
        seen=set()
        for rel in r["relations"]:
            fields(rel,("kind","target"))
            target=rel["target"]
            require(target in rk and target!=k and rel["kind"] in {"supersedes","extends","retires","conflicts"},
                    "invalid requirement relation")
            pair=(rel["kind"],target)
            require(pair not in seen,"duplicate requirement relation")
            seen.add(pair)
            require(reqs[target]["scope"]==r["scope"],"cross-scope relation requires explicit separate obligation")
            if rel["kind"] in {"supersedes","retires"}:
                require(reqs[target]["rule_key"]==r["rule_key"],"replacement must refer to same atomic rule")
                if r["state"] not in {"DRAFT","CONFLICT"}:
                    require(reqs[target]["state"] not in {"DRAFT","CONFLICT"},
                            "approved replacement cannot rely on unapproved target")
                if r["state"]=="CURRENT":
                    require(reqs[target]["state"] in {"CURRENT","RETIRED"},
                            "current rule cannot replace a future pending rule")
            if rel["kind"]!="conflicts":
                req_graph[k].add(target)
        if any(rel["kind"]=="retires" for rel in r["relations"]):
            require(len(r["relations"])==1,"retirement must be an explicit single atomic transition")
    acyclic(req_graph)
    for k,f in features.items():
        fields(f,("id","name","aliases","lifecycle","predecessors","requirements","source_refs",
                  "entrypoints","asset_ids","unknowns","details","review_ref"))
        label(f["name"])
        labels(f["aliases"])
        require(f["lifecycle"] in {"ACTIVE","RETIRED","LEGACY_UNSPECIFIED"},"invalid feature lifecycle")
        basis=refs(f["source_refs"],sk,True)
        refs(f["requirements"],rk)
        refs(f["asset_ids"],ak)
        feature_graph[k]=refs(f["predecessors"],fk)
        require(k not in feature_graph[k],"self predecessor")
        labels(f["unknowns"])
        fields(f["details"],("preconditions","operations","interfaces","data","side_effects"))
        for v in f["details"].values():
            labels(v)
        require(isinstance(f["entrypoints"],list),"entrypoints must be array")
        for entry in f["entrypoints"]:
            fields(entry,("kind","source_ref"))
            require(entry["kind"] in ENTRY_KINDS and entry["source_ref"] in basis,"invalid entrypoint")
            checked_source(entry["source_ref"],sources,{"implementation"})
            if f["lifecycle"]!="RETIRED":
                require(not sources[entry["source_ref"]].get("revision"),"live entrypoint requires working source")
        if f["review_ref"] is not None:
            checked_source(f["review_ref"],sources,{"review"})
        if f["lifecycle"]=="LEGACY_UNSPECIFIED":
            require(not f["requirements"],"legacy observations cannot declare approved requirements")
        for asset in f["asset_ids"]:
            require(k in assets[asset]["feature_ids"],"inconsistent feature/asset reference")
    acyclic(feature_graph)
    for k,a in assets.items():
        fields(a,("id","native_key","path","feature_ids","requirement_ids","assertion_refs","driver_refs","review_ref"),("lifecycle","assertion_obligations","retirement",))
        require(a.get("lifecycle","ACTIVE") in {"ACTIVE","RETIRED"},"invalid asset lifecycle")
        label(a["native_key"],500)
        path_name(a["path"])
        fs=refs(a["feature_ids"],fk,True)
        rs=refs(a["requirement_ids"],rk)
        ars=refs(a["assertion_refs"],sk,True)
        drs=refs(a["driver_refs"],sk,True)
        if "assertion_obligations" in a:
            mapping=a["assertion_obligations"]
            require(isinstance(mapping,dict) and set(mapping)==ars,"every assertion needs a declared obligation mapping")
            mapped=set()
            for ids in mapping.values():
                mapped.update(refs(ids,rs))
            require(mapped==rs,"assertion mappings must cover every indexed obligation")
        require(any(sources[x]["path"]==a["path"] and sources[x]["kind"]=="test" for x in ars|drs),
                "asset requires actual test source")
        for x in ars|drs:
            checked_source(x,sources,{"test"})
            if a.get("lifecycle","ACTIVE")=="ACTIVE":
                require(not sources[x].get("revision"),"active test requires working source")
        require(rs<=set().union(*(set(features[f]["requirements"]) for f in fs)),
                "test obligation lacks feature relationship")
        for f in fs:
            require(k in features[f]["asset_ids"],"inconsistent asset/feature reference")
        if a["review_ref"] is not None:
            checked_source(a["review_ref"],sources,{"review"})
    for key,a in assets.items():
        if "retirement" in a:
            require(a.get("lifecycle")=="RETIRED","retirement record requires retired asset")
            row=a["retirement"]
            fields(row,("replacement_asset_ids","review_ref","reason"))
            replacements=refs(row["replacement_asset_ids"],ak,True)
            require(key not in replacements and all(assets[x].get("lifecycle","ACTIVE")=="ACTIVE" for x in replacements),
                    "retirement requires active replacement assets")
            checked_source(row["review_ref"],sources,{"review"})
            require(states[row["review_ref"]]=="SOURCE_MATCH","retirement review source stale")
            label(row["reason"],1000)
            require(set(a["requirement_ids"])<=set().union(*(set(assets[x]["requirement_ids"]) for x in replacements)),
                    "replacement assets omit retired asset obligation")
            require({f for f in a["feature_ids"] if features[f]["lifecycle"]!="RETIRED"}<=
                    set().union(*(set(assets[x]["feature_ids"]) for x in replacements)),
                    "replacement assets omit retired asset feature")
    seen=set()
    for a in assets.values():
        key=(a["path"],a["native_key"])
        if a.get("lifecycle","ACTIVE")=="ACTIVE":
            require(key not in seen,"duplicate active test asset")
            seen.add(key)
    for e in edges.values():
        fields(e,("id","from","to","kind","source_refs","evidence_level","unknowns"))
        require(e["from"] in fk and e["to"] in fk and e["from"]!=e["to"],"invalid feature dependency")
        label(e["kind"],128)
        refs(e["source_refs"],sk,True)
        level=e["evidence_level"]
        require(type(level) is int and 1<=level<=5,"invalid dependency evidence level")
        if level>=4:
            kinds={sources[x]["kind"] for x in e["source_refs"]}
            require({"observation","review"}<=kinds,
                    "runtime dependency lead requires observed operation and independent review locators")
            require(level!=4 or "test" in kinds,"level 4 dependency lead requires native test locator")
            # Levels describe the submitted evidence category, never a
            # mechanically certified runtime fact. Existing source staleness
            # and conservative dependency expansion remain authoritative.
        labels(e["unknowns"])
    def matched(ids):
        return all(states[x]=="SOURCE_MATCH" for x in ids if x is not None)
    rs={}
    for k,r in reqs.items():
        ok=matched(r["source_refs"]+[r["approval_ref"],r["review_ref"]])
        rs[k]="STALE" if not ok else "CONFLICT" if r["state"]=="CONFLICT" else "UNVERIFIED"
    ast={}
    for k,a in assets.items():
        ast[k]="STALE" if (not matched(a["assertion_refs"]+a["driver_refs"]+[a["review_ref"]])
                 or any(rs[x]=="STALE" for x in a["requirement_ids"])) else "UNREVIEWED"
    fs={}
    for k,f in features.items():
        fs[k]="STALE" if (not matched(f["source_refs"]+[f["review_ref"]]) or
                any(rs[x]=="STALE" for x in f["requirements"]) or
                any(ast[x]=="STALE" for x in f["asset_ids"] if assets[x].get("lifecycle","ACTIVE")=="ACTIVE")) else "UNVERIFIED"
    es={k:"STALE" if not matched(e["source_refs"]) else "UNVERIFIED" for k,e in edges.items()}
    defects=index(data.get("known_defects",[]))
    ds={}
    for key,d in defects.items():
        fields(d,("id","feature_ids","asset_ids","source_refs","review_ref"))
        fs_ids=refs(d["feature_ids"],fk,True)
        as_ids=refs(d["asset_ids"],ak,True)
        src_ids=refs(d["source_refs"],sk,True)
        require(any(sources[x]["kind"] in {"history","spec","contract"} for x in src_ids),
                "known defect requires historical authority locator")
        checked_source(d["review_ref"],sources,{"review"})
        active={i for i in fs_ids if features[i]["lifecycle"]!="RETIRED"}
        require(active and all(assets[a].get("lifecycle","ACTIVE")=="ACTIVE" and
                set(assets[a]["feature_ids"])&active for a in as_ids),"known defect lacks active regression asset")
        require(active<=set().union(*(set(assets[a]["feature_ids"]) for a in as_ids)),
                "known defect feature not covered by regression asset")
        ds[key]="STALE" if not matched(d["source_refs"]+[d["review_ref"]]) or any(ast[a]=="STALE" for a in as_ids) else "REVIEW_REQUIRED"
    return {"sources":sources,"requirements":reqs,"features":features,"edges":edges,"assets":assets,
            "known_defects":defects,"defect_states":ds,
            "source_states":states,"requirement_states":rs,"feature_states":fs,"asset_states":ast,"edge_states":es}


def effective(model,scope,view):
    reqs=model["requirements"]
    states=model["requirement_states"]
    eligible={"CURRENT"} if view=="current" else {"CURRENT","APPROVED","PENDING_IMPLEMENTATION"}
    scoped={k:r for k,r in reqs.items() if r["scope"]==scope}
    active={k for k,r in scoped.items() if r["state"] in eligible}
    problems=[]
    for k,r in scoped.items():
        if r["state"]=="CONFLICT" or (r["state"] in eligible|{"RETIRED"} and states[k]=="STALE"):
            problems.append({"id":k,"reason":"stale source or unresolved declared conflict"})
    # Never silently fall back when a relevant current or target authority has drifted.
    suppressed=set()
    for k in sorted(active):
        r=scoped[k]
        if states[k]=="STALE":
            continue
        for rel in r["relations"]:
            other=rel["target"]
            if rel["kind"]=="conflicts" and other in active:
                problems.append({"id":k,"other":other,"reason":"explicit active conflict"})
            if rel["kind"] in {"supersedes","retires"} and other in active:
                if states[other]=="STALE":
                    problems.append({"id":k,"other":other,"reason":"replacement source stale"})
                else:
                    suppressed.add(other)
    terminal=active-suppressed
    # Competing terminal decisions include tombstones; a retirement cannot silently
    # win over another approved replacement.
    grouped={}
    for k in sorted(terminal):
        grouped.setdefault(scoped[k]["rule_key"],[]).append(k)
    for key,ids in grouped.items():
        if len(ids)>1:
            problems.append({"rule_key":key,"ids":ids,"reason":"multiple active atomic rules without approved replacement"})
    selected={k for k in terminal if not any(x["kind"]=="retires" for x in scoped[k]["relations"])}
    if not scoped or not selected:
        problems.append({"reason":"no effective obligation candidates for explicit scope"})
    return {"scope":scope,"view":view,"status":"BLOCKED" if problems else "REVIEW_REQUIRED",
            "effective_candidates":sorted(selected) if not problems else [],
            "unresolved_candidates":sorted(selected) if problems else [],
            "suppressed":sorted(suppressed),"problems":problems,
            "note":"Recorded approval/review references and matching bytes are not proof of approval, semantic completeness, implementation or PASS."}


def page(rows,limit,offset):
    require(type(limit) is int and 1<=limit<=100 and type(offset) is int and offset>=0,"invalid page")
    return {"total":len(rows),"offset":offset,"items":rows[offset:offset+limit],
            "next_offset":offset+limit if offset+limit<len(rows) else None}


def discover(root,spec_roots,reuse=None,updated=None):
    roots=[path_name(x).rstrip("/") for x in spec_roots]
    records=[]
    cache_stats={"reused":0,"parsed":0}
    reuse=reuse or {}
    unknown={"unsupported_files":0,"unreadable_or_oversize":0,"excluded_sensitive_or_internal":0}
    paths=tracked_paths(root)
    for name in paths:
        try:
            path=direct(root,name)
        except (ValueError,OSError):
            unknown["excluded_sensitive_or_internal"]+=1
            continue
        rel=PurePosixPath(name)
        in_specs=any(name==r or name.startswith(r+"/") for r in roots)
        is_doc=rel.suffix.lower() in {".md",".rst",".txt",".yaml",".yml",".json"}
        is_spec=(in_specs and is_doc) or rel.name=="spec.md"
        if rel.name=="constitution.md" or name=="AGENTS.md":
            records.append({"kind":"policy-candidate","path":name})
        if is_spec:
            records.append({"kind":"spec-artifact-candidate","path":name})
        if rel.name in MODULES:
            records.append({"kind":"module","path":name})
        if TEST_NAME.search(name) and rel.suffix.lower() in LANGS and not is_spec:
            records.append({"kind":"test-asset-candidate","path":name})
        if rel.suffix.lower() not in LANGS and not is_spec:
            unknown["unsupported_files"]+=1
            continue
        try:
            raw=read_bytes(path)
            lines=raw.decode("utf-8").splitlines()
        except (ValueError,OSError,UnicodeError):
            unknown["unreadable_or_oversize"]+=1
            continue
        digest=hash_bytes(raw)
        previous=reuse.get(name)
        allowed={"obligation-candidate"} if is_spec else set(PATTERNS)
        rows=previous.get("records") if isinstance(previous,dict) else None
        if (isinstance(rows,list) and previous.get("sha256")==digest and
                all(isinstance(row,dict) and set(row)=={"kind","path","line"} and row["path"]==name and
                    isinstance(row["kind"],str) and row["kind"] in allowed and
                    type(row["line"]) is int and 1<=row["line"]<=len(lines) for row in rows)):
            cache_stats["reused"]+=1
        else:
            rows=[]
            cache_stats["parsed"]+=1
            for i,line in enumerate(lines,1):
                if is_spec:
                    if re.search(r"^\s*#{1,6}\s|\b(?:FR|SC|REQ|AC)-\d+\b|^\s*(?:Given|When|Then)\b",line,re.I):
                        rows.append({"kind":"obligation-candidate","path":name,"line":i})
                else:
                    for kind,pattern in PATTERNS.items():
                        if pattern.search(line):
                            rows.append({"kind":kind,"path":name,"line":i})
        if updated is not None:
            updated[name]={"sha256":digest,"records":rows}
        records.extend(rows)
    records.sort(key=lambda r:(r["path"],r.get("line",0),r["kind"]))
    counts={}
    for r in records:
        counts[r["kind"]]=counts.get(r["kind"],0)+1
    return {"status":"DISCOVERY_ONLY","spec_roots":roots,"git_paths":len(paths),
            "counts":counts,"unknown":unknown,"coverage":"UNKNOWN","cache":cache_stats,
            "limitations":["Heuristic candidates only; dynamic, generated, ignored and unsupported entries may be missing.",
                           "No inference of approval or business feature count. Expand actual project layouts and inspect relevant sources."],
            "records":records}


def scan(root,spec_roots,limit,offset):
    result=discover(root,spec_roots)
    result["records"]=page(result["records"],limit,offset)
    return result


def query(model,target,limit,offset):
    target=label(target,1024)
    ids=set()
    sources=model["sources"]
    for k,s in sources.items():
        if target in (k,s["path"]):
            ids.add(k)
    selected=[]
    for k,r in model["requirements"].items():
        if target in (k,r["rule_key"]) or ids.intersection(r["source_refs"]+[r["approval_ref"],r["review_ref"]]):
            selected.append(("requirement",k))
    for k,f in model["features"].items():
        if target in [k,f["name"],*f["aliases"],*f["requirements"],*f["asset_ids"]] or ids.intersection(f["source_refs"]+[f["review_ref"]]):
            selected.append(("feature",k))
    for k,a in model["assets"].items():
        if target in [k,a["path"],a["native_key"],*a["requirement_ids"],*a["feature_ids"]] or ids.intersection(a["assertion_refs"]+a["driver_refs"]+[a["review_ref"]]):
            selected.append(("asset",k))
    for k,e in model["edges"].items():
        if target in (k,e["from"],e["to"]) or ids.intersection(e["source_refs"]):
            selected.append(("edge",k))
    # Expand only one explicit relationship hop from the direct matches.
    initial=set(selected)
    for kind,k in initial:
        if kind=="feature":
            f=model["features"][k]
            selected.extend(("requirement",x) for x in f["requirements"])
            selected.extend(("asset",x) for x in f["asset_ids"])
            selected.extend(("edge",x) for x,e in model["edges"].items() if k in (e["from"],e["to"]))
        elif kind=="requirement":
            selected.extend(("feature",x) for x,f in model["features"].items() if k in f["requirements"])
            selected.extend(("asset",x) for x,a in model["assets"].items() if k in a["requirement_ids"])
        elif kind=="asset":
            a=model["assets"][k]
            selected.extend(("feature",x) for x in a["feature_ids"])
            selected.extend(("requirement",x) for x in a["requirement_ids"])
    lookup={"requirement":("requirements","requirement_states"),"feature":("features","feature_states"),
            "asset":("assets","asset_states"),"edge":("edges","edge_states")}
    out=[]
    for kind,k in sorted(set(selected)):
        group,state=lookup[kind]
        r=model[group][k]
        # Bounded record metadata and exact locators, no source bodies.
        if kind=="feature":
            detail={"name":r["name"],"lifecycle":r["lifecycle"],"requirements":r["requirements"],
                    "asset_ids":r["asset_ids"],"entrypoints":r["entrypoints"],"unknowns":r["unknowns"]}
            refs_=r["source_refs"]+[r["review_ref"]]
        elif kind=="requirement":
            detail={"rule_key":r["rule_key"],"scope":r["scope"],"declared_state":r["state"],"relations":r["relations"]}
            refs_=r["source_refs"]+[r["approval_ref"],r["review_ref"]]
        elif kind=="asset":
            detail={"path":r["path"],"native_key":r["native_key"],"requirement_ids":r["requirement_ids"],"feature_ids":r["feature_ids"]}
            refs_=r["assertion_refs"]+r["driver_refs"]+[r["review_ref"]]
        else:
            detail={"from":r["from"],"to":r["to"],"kind":r["kind"],"evidence_level":r["evidence_level"],"unknowns":r["unknowns"]}
            refs_=r["source_refs"]
        locators=[{"id":x,"path":sources[x]["path"],"revision":sources[x].get("revision"),"start_line":sources[x]["start_line"],"end_line":sources[x]["end_line"],
                   "status":model["source_states"][x]} for x in sorted(set(refs_)-{None})]
        # A single large feature must not flood the model. Full data remains local.
        for key,val in list(detail.items()):
            if isinstance(val,list):
                detail[key]={"items":val[:20],"total":len(val),"omitted":max(0,len(val)-20)}
        out.append({"id":k,"kind":kind,"state":model[state][k],"detail":detail,
                    "sources":{"items":locators[:20],"total":len(locators),"omitted":max(0,len(locators)-20)}})
    return {"status":"REVIEW_REQUIRED","matches":page(out,limit,offset),"coverage":"UNKNOWN",
            "note":"Advisory index only. No match does not mean no impact. Inspect full records and actual sources when incomplete."}


def record(model,kind,target,limit,offset):
    """Expand one record only; every array can be paged independently by repeated offset."""
    require(kind in {"sources","requirements","features","edges","assets"},"invalid record kind")
    target=ident(target)
    require(target in model[kind],"unknown record")
    def bounded(value):
        if isinstance(value,list):
            return page(value,limit,offset)
        if isinstance(value,dict):
            return {key:bounded(val) for key,val in value.items()}
        return value
    states={"sources":"source_states","requirements":"requirement_states","features":"feature_states",
            "edges":"edge_states","assets":"asset_states"}
    return {"status":"REVIEW_REQUIRED","kind":kind,"id":target,"record":bounded(model[kind][target]),
            "state":model[states[kind]][target],"coverage":"UNKNOWN",
            "note":"Advisory metadata, not current run evidence. Resolve cited source IDs separately."}


def audit(root,model,spec_roots,limit,offset):
    all_rows=[]
    # One scan, and indexed path/kind comparisons; no repeated full traversal.
    mapped={}
    for f in model["features"].values():
        if f["lifecycle"]=="RETIRED":
            continue
        for e in f["entrypoints"]:
            s=model["sources"][e["source_ref"]]
            mapped.setdefault((s["path"],e["kind"]),[]).append((s["start_line"],s["end_line"]))
    tests={a["path"] for a in model["assets"].values()}
    mapped_specs={}
    for r in model["requirements"].values():
        for key in r["source_refs"]:
            s=model["sources"][key]
            if s["kind"] in AUTHORITY:
                mapped_specs.setdefault(s["path"],[]).append((s["start_line"],s["end_line"]))
    result=discover(root,spec_roots)
    for row in result["records"]:
        if row["kind"] in ENTRY_KINDS:
            ranges=mapped.get((row["path"],row["kind"]),[])
            if not ranges or ("line" in row and not any(a<=row["line"]<=b for a,b in ranges)):
                all_rows.append(dict(row,issue="unmapped-entry-candidate"))
        if row["kind"]=="test-asset-candidate" and row["path"] not in tests:
            all_rows.append(dict(row,issue="unmapped-test-candidate"))
        if row["kind"]=="obligation-candidate" and not any(a<=row["line"]<=b for a,b in mapped_specs.get(row["path"],[])):
            all_rows.append(dict(row,issue="unmapped-spec-candidate"))
    for kind,group in (("feature","feature_states"),("asset","asset_states"),("requirement","requirement_states")):
        for key,state in model[group].items():
            if state=="STALE":
                all_rows.append({"kind":kind,"id":key,"issue":"stale-source"})
    covered=set().union(*(set(a["requirement_ids"]) for a in model["assets"].values()))
    for key,r in model["requirements"].items():
        if r["state"] in {"CURRENT","APPROVED","PENDING_IMPLEMENTATION"} and key not in covered:
            all_rows.append({"kind":"requirement","id":key,"issue":"no-indexed-test"})
    for key,a in model["assets"].items():
        if not a["requirement_ids"]:
            all_rows.append({"kind":"asset","id":key,"issue":"no-authority-mapping"})
    return {"status":"REVIEW_REQUIRED","coverage":"UNKNOWN","unknown":result["unknown"],"issues":page(all_rows,limit,offset),
            "note":"Heuristic gaps, not a completeness proof. Inspect unmapped and dynamic paths."}


def catalog_path(root,value):
    # The canonical catalog is the sole permitted verification-internal input.
    if value==CATALOG:
        p=root/CATALOG
        require(p.resolve()==p,"redirected catalog")
        return p
    return direct(root,value)


def read_catalog(root,value):
    raw=read_bytes(catalog_path(root,value))
    def no_duplicates(pairs):
        result={}
        for k,v in pairs:
            require(k not in result,"duplicate JSON member")
            result[k]=v
        return result
    return json.loads(raw.decode("utf-8"),object_pairs_hook=no_duplicates)


def summary(model):
    def counts(values):
        out={}
        for v in values:
            out[v]=out.get(v,0)+1
        return out
    return {"status":"STRUCTURE_CHECKED_REVIEW_REQUIRED","coverage":"UNKNOWN",
            "sources":counts(model["source_states"].values()),
            "requirements":counts(model["requirement_states"].values()),
            "features":counts(model["feature_states"].values()),
            "assets":counts(model["asset_states"].values()),"edges":counts(model["edge_states"].values()),
            "registered_features":len(model["features"]),
            "features_with_indexed_tests":sum(bool(x["asset_ids"]) for x in model["features"].values()),
            "verified_features":0,"runtime_status":"NOT_RUN",
            "note":"No feature or test execution verified by this tool; matching source hashes do not imply FRESH or VALID."}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=("scan","fingerprint","validate","query","record","effective","audit"))
    p.add_argument("--root",default=".")
    p.add_argument("--candidate",default=CATALOG)
    p.add_argument("--spec-root",action="append")
    p.add_argument("--path")
    p.add_argument("--revision")
    p.add_argument("--start-line",type=int)
    p.add_argument("--end-line",type=int)
    p.add_argument("--target")
    p.add_argument("--kind",choices=("sources","requirements","features","edges","assets"))
    p.add_argument("--scope")
    p.add_argument("--view",choices=("current","target"),default="target")
    p.add_argument("--limit",type=int,default=10)
    p.add_argument("--offset",type=int,default=0)
    args=p.parse_args()
    try:
        root=project(args.root)
        roots=args.spec_root or ["specs",".specify/bugs",".specify/memory"]
        if args.action=="scan":
            result=scan(root,roots,args.limit,args.offset)
        elif args.action=="fingerprint":
            result=fingerprint(root,args.path,args.start_line,args.end_line,args.revision)
        else:
            model=validate(root,read_catalog(root,args.candidate))
            if args.action=="validate":
                result=summary(model)
            elif args.action=="query":
                result=query(model,args.target,args.limit,args.offset)
            elif args.action=="record":
                result=record(model,args.kind,args.target,args.limit,args.offset)
            elif args.action=="effective":
                result=effective(model,label(args.scope,128),args.view)
                for key in ("effective_candidates","unresolved_candidates","suppressed","problems"):
                    result[key]=page(result[key],args.limit,args.offset)
            else:
                result=audit(root,model,roots,args.limit,args.offset)
        print(json.dumps(result,ensure_ascii=True,indent=2))
        return 2 if result.get("status")=="BLOCKED" else 0
    except (OSError,ValueError,KeyError,TypeError,AttributeError,UnicodeError,subprocess.SubprocessError) as exc:
        print(json.dumps({"status":"BLOCKED","error_type":type(exc).__name__,
                          "note":"Knowledge unavailable or invalid; inspect inputs locally and broaden analysis."}),file=sys.stderr)
        return 2


if __name__=="__main__":
    sys.exit(main())
