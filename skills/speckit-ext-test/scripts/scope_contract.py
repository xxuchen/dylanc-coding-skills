#!/usr/bin/env python3
"""Stage 3.1 scope contract: reviewed actual diff, mandatory native cases and test changes."""
import json
from pathlib import Path
import argparse
import sys
import subprocess
import knowledge as k
import reconcile as r


def canonical(value):
    return r.sha(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode("utf-8"))


def base_blob(root,base,path):
    if base is None:
        return None
    k.path_name(path) if path!=k.CATALOG else None
    raw=r.git(root,"--literal-pathspecs","ls-tree","-z",base,"--",path)
    if not raw:
        return None
    rows=raw.rstrip(b"\0").split(b"\0")
    r.require(len(rows)==1,"ambiguous baseline file")
    meta,name=rows[0].split(b"\t",1)
    mode,kind,oid=meta.split()
    r.require(name.decode("utf-8")==path and mode in (b"100644",b"100755") and kind==b"blob","unsupported baseline input")
    return r.git(root,"cat-file","blob",oid.decode("ascii"))


def previous_catalog(root,base):
    raw=base_blob(root,base,k.CATALOG)
    if raw is None:
        return None
    r.require(len(raw)<=k.MAX_BYTES,"baseline catalog too large")
    return json.loads(raw.decode("utf-8"))


def all_pending(root):
    return r.workspace_pending(root)


def catalog_paths(model):
    paths=set()
    if model is not None:
        for a in model["assets"].values():
            if a.get("lifecycle","ACTIVE")!="ACTIVE":
                continue
            paths.add(a["path"])
            for i in a["assertion_refs"]+a["driver_refs"]:
                paths.add(model["sources"][i]["path"])
    return paths


def facts(root,plan,spec,model):
    delta=r.git_changes(root,plan["baseline"])
    base=delta["base"]
    r.require(base is not None,"resolve and review an actual Git comparison commit")
    old_catalog=previous_catalog(root,base)
    if model is not None and old_catalog is not None:
        current_catalog=k.read_catalog(root,k.CATALOG)
        r.preserve_history(old_catalog,current_catalog)
    if model is None:
        r.require(old_catalog is None and base_blob(root,delta["head"],k.CATALOG) is None,
                  "managed catalog is missing")
    paths=set(delta["changes"])
    unknown=list(delta["unknown"])
    current=r.manifest(root,spec["extra_inputs"])
    unknown+=current["unknown"]
    # A current input hash is not a trusted previous runtime identity.
    prior_id=spec.get("baseline_run")
    prior_hash=None
    if prior_id:
        prior_path=r.local_file(r.run_directory(root,prior_id),"workspace.baseline.json")
        prior=r.read_json(prior_path)
        changes,uncertainty=r.compare(prior,current)
        paths.update(changes)
        unknown+=uncertainty
        prior_hash=r.digest(prior_path)
    else:
        unknown.append("no prior reviewed byte baseline")
    required_features=set()
    required_reqs=set()
    required_assets=set()
    required_defects={}
    effective={}
    if model is not None:
        # Include selected feature sources as seeds so unchanged but related features
        # still receive their expected regression coverage.
        selected=k.refs(spec["feature_ids"],set(model["features"]))
        seed={model["sources"][i]["path"] for f in selected for i in model["features"][f]["source_refs"]}
        impact=r.impacted(model,paths|seed,unknown)
        required_features=set(impact["regression_candidates"])|selected
        if spec["mode"]=="full_analysis":
            required_features={i for i,f in model["features"].items() if f["lifecycle"]!="RETIRED"}
        for scope in sorted({model["requirements"][q]["scope"] for f in required_features
                             for q in model["features"][f]["requirements"]} | {spec["scope"]}):
            eff=k.effective(model,scope,spec["view"])
            # Empty scope in a wholly legacy catalog must be reviewed by full analysis.
            if not any(q["scope"]==scope for q in model["requirements"].values()):
                r.require(spec["mode"]=="full_analysis","catalog scope has no authority")
                effective[scope]=[]
            else:
                r.require(eff["status"]!="BLOCKED","unresolved relevant authority")
                effective[scope]=eff["effective_candidates"]
        # Defect-added features can have further ordinary dependencies. Close
        # both relationship types together, not just the known-defect loop.
        while True:
            previous=set(required_features)
            extra_paths={model["sources"][sid]["path"] for fid in required_features
                         for sid in model["features"][fid]["source_refs"]}
            related=r.impacted(model,extra_paths,[])
            required_features.update(related["regression_candidates"])
            for did,d in model.get("known_defects",{}).items():
                if set(d["feature_ids"])&required_features:
                    r.require(model["defect_states"][did]!="STALE","historical defect mapping stale")
                    required_defects[did]=sorted(d["asset_ids"])
                    required_features.update(f for f in d["feature_ids"] if model["features"][f]["lifecycle"]!="RETIRED")
                    for aid in d["asset_ids"]:
                        required_features.update(f for f in model["assets"][aid]["feature_ids"] if model["features"][f]["lifecycle"]!="RETIRED")
            if required_features==previous:
                break
        for scope in sorted({model["requirements"][q]["scope"] for f in required_features
                             for q in model["features"][f]["requirements"]}-set(effective)):
            eff=k.effective(model,scope,spec["view"])
            r.require(eff["status"]!="BLOCKED","expanded regression authority unresolved")
            effective[scope]=eff["effective_candidates"]
        allowed={q for v in effective.values() for q in v}
        for f in required_features:
            feature=model["features"][f]
            r.require(feature["lifecycle"]!="RETIRED","retired feature cannot be selected")
            required_reqs.update(set(feature["requirements"])&allowed)
            for a in feature["asset_ids"]:
                if model["assets"][a].get("lifecycle","ACTIVE")=="ACTIVE":
                    required_assets.add(a)
        required_reqs.update(set(impact["affected_requirements"])&allowed)
        # Every applicable explicitly reviewed scope obligation is a candidate, including
        # a newly approved one not yet mapped to a feature.
        required_reqs.update(effective.get(spec["scope"],[]))
        unknown=list(dict.fromkeys(impact["reasons"]))
    managed=catalog_paths(model)
    if old_catalog is not None:
        old_sources=k.index(old_catalog["sources"])
        for a in old_catalog["assets"]:
            if a.get("lifecycle","ACTIVE")=="ACTIVE":
                managed.add(a["path"])
                managed.update(old_sources[i]["path"] for i in a["assertion_refs"]+a["driver_refs"])
    tests={}
    # Git layers identify edited/new/deleted paths; managed files are checked by bytes
    # even when a refreshed catalog has the same new fingerprint or index flags hide it.
    for path in sorted(paths|managed):
        if path not in managed and not (k.TEST_NAME.search(path) and Path(path).suffix.lower() in k.LANGS):
            continue
        old=base_blob(root,base,path)
        dest=r.safe_path(root,path)
        after=r.digest(dest) if dest.is_file() else None
        before=r.sha(old) if old is not None else None
        if before!=after:
            tests[path]={"before_sha256":before,"after_sha256":after}
    return {"schema_version":1,"base":base,"head":delta["head"],"workspace":current["workspace"],
            "workspace_sha256":canonical(current),"catalog_sha256":spec["catalog_sha256"],
            "baseline_sha256":prior_hash,"plan_sha256":canonical({x:y for x,y in plan.items() if x!="knowledge_binding"}),
            "changed_paths":sorted(paths),"git_changes":delta["changes"],"unknowns":unknown,
            "required_features":sorted(required_features),"required_requirements":sorted(required_reqs),
            "required_assets":sorted(required_assets),"effective":effective,"test_changes":tests,"required_defects":required_defects}


def reuse_facts(root,plan,original,actual):
    """Permit only a reviewed same-content commit transition for external reuse.

    Caller has already checked the original content identity and clean worktree.
    Never use this relaxation for freeze, execution or a fresh PASS.
    """
    r.require(set(original)==set(actual),"scope fact schema changed")
    r.require(plan["baseline"]==original["base"]==actual["base"],
              "reuse requires a fixed comparison commit")
    old,new=original["head"],actual["head"]
    r.require(r.COMMIT.fullmatch(old) and r.COMMIT.fullmatch(new),"invalid scope commit identity")
    if old!=new:
        result=subprocess.run(["git","-C",str(root),"merge-base","--is-ancestor",old,new],
                              stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=60)
        r.require(result.returncode==0,"reuse commit is not descended from reviewed HEAD")
    # These are the only facts that can legitimately differ after committing
    # identical reviewed bytes. Required obligations, mappings, extra inputs,
    # prior baseline, test byte changes and changed paths must still match.
    transient={"head","workspace_sha256","git_changes","unknowns"}
    r.require({x:y for x,y in original.items() if x not in transient}==
              {x:y for x,y in actual.items() if x not in transient},
              "reviewed scope or obligations changed")
    r.require(set(original["git_changes"])==set(actual["git_changes"]),
              "reviewed Git change paths changed")
    # Only index/HEAD transition reasons are tolerated. New ambiguity (including
    # nonancestor history, unmapped inputs and stale authority) blocks reuse.
    benign={"Git index changed; inspect staged semantics","HEAD changed; inspect committed history"}
    r.require(set(actual["unknowns"])-benign<=set(original["unknowns"])-benign,
              "new uncertainty after commit")
    return original


def validate(root,run,plan,spec,review,model,*,reuse=False):
    actual=facts(root,plan,spec,model)
    facts_path=r.local_file(run,"scope.facts.json")
    recorded=r.read_json(facts_path)
    r.require(r.digest(facts_path)==review["scope_facts_sha256"],"scope facts evidence changed")
    if recorded!=actual:
        r.require(reuse,"scope review does not bind actual comparison, plan or input bytes")
        actual=reuse_facts(root,plan,recorded,actual)
    required_f=set(actual["required_features"])
    required_q=set(actual["required_requirements"])
    eligible={q for values in actual["effective"].values() for q in values}
    r.require(set(spec["requirement_ids"])<=eligible,"review includes an ineffective catalog obligation")
    r.require(required_f<=set(spec["feature_ids"]),"impact candidate feature missing from reviewed scope")
    r.require(required_q<=set(spec["requirement_ids"]),"effective/impacted obligation missing from reviewed scope")
    r.require(required_q<=set(plan["requirements"]),"required obligation missing from plan")
    # Deliberately conservative: no implicit exclusion of impact candidates.
    for f in required_f:
        r.require(bool(plan["regressions"].get("feature:"+f)),"required feature regression missing: "+f)
    native=plan.get("asset_execution",{})
    r.require(isinstance(native,dict) and set(native)==set(actual["required_assets"]),
              "every required native test must be explicitly scheduled")
    jobs={j["id"]:j for j in plan["jobs"]}
    native_pairs=set()
    for aid in actual["required_assets"]:
        asset=model["assets"][aid]
        entry=native[aid]
        k.fields(entry,("path","job","case"))
        r.require(entry["path"]==asset["path"] and entry["case"]==asset["native_key"] and
                  entry["job"] in jobs and bool(jobs[entry["job"]].get("junit")),
                  "native asset case/job/path mismatch: "+aid)
        pair={"job":entry["job"],"case":entry["case"]}
        key=(entry["job"],entry["case"])
        r.require(key not in native_pairs,"one native result cannot impersonate separate assets")
        native_pairs.add(key)
        r.require(set(asset["requirement_ids"])<=required_q,"active test refers to ineffective/unselected obligation")
        for q in asset["requirement_ids"]:
            r.require(pair in plan["requirements"].get(q,[]),"native asset absent from obligation execution: "+aid)
        for f in set(asset["feature_ids"])&required_f:
            r.require(pair in plan["regressions"].get("feature:"+f,[]),"native asset absent from feature regression: "+aid)
    for did,aids in actual["required_defects"].items():
        refs=plan["regressions"].get("defect:"+did,[])
        r.require(all({"job":native[aid]["job"],"case":native[aid]["case"]} in refs for aid in aids),
                  "historical defect regression missing: "+did)
    evidence_hashes={}
    rows=review["test_change_reviews"]
    r.require(isinstance(rows,list),"test change reviews must be array")
    seen=set()
    for row in rows:
        k.fields(row,("path","before_sha256","after_sha256","decision","reason","evidence","evidence_sha256",
                      "assertions_reviewed","coverage_reviewed","operation_reviewed"))
        path=row["path"]
        r.require(path in actual["test_changes"] and path not in seen,"unexpected/duplicate test-change review")
        seen.add(path)
        r.require(all(row[x]==actual["test_changes"][path][x] for x in ("before_sha256","after_sha256")),
                  "actual test bytes differ from reviewed change")
        r.require(row["decision"]=="APPROVED" and all(row[x] is True for x in
                  ("assertions_reviewed","coverage_reviewed","operation_reviewed")),"test change lacks independent review")
        k.label(row["reason"],1000)
        ev=r.local_file(run,row["evidence"])
        r.require(ev.is_file() and ev.stat().st_size>0 and r.digest(ev)==row["evidence_sha256"],
                  "test-change review evidence missing or changed")
        r.require(ev.name!=spec["review"],"test change evidence must be separate")
        evidence_hashes[ev.name]=row["evidence_sha256"]
    r.require(seen==set(actual["test_changes"]),"actual test modification lacks bound review")
    return {"facts_sha256":canonical(actual),"test_review_evidence":evidence_hashes}


def prepare(root,run,action):
    """Derive exact facts/review draft, never populate approvals."""
    r.require(not (run/"freeze.json").exists() and not (run/"gate.json").exists(),"scope preparation requires unfrozen run")
    plan_path=r.local_file(run,"plan.json")
    plan=r.read_json(plan_path)
    spec=plan["knowledge_binding"]
    model=k.validate(root,k.read_catalog(root,k.CATALOG)) if r.catalog_hash(root) is not None else None
    value=facts(root,plan,spec,model)
    if action=="suggest":
        return {"status":"REVIEW_REQUIRED","base":value["base"],
                "required_features":k.page(value["required_features"],20,0),
                "required_requirements":k.page(value["required_requirements"],20,0),
                "required_assets":k.page(value["required_assets"],20,0),
                "missing_features":sorted(set(value["required_features"])-set(spec["feature_ids"]))[:20],
                "missing_requirements":sorted(set(value["required_requirements"])-set(plan["requirements"]))[:20],
                "test_changes":len(value["test_changes"]),"note":"Complete plan before drafting; no approval."}
    name=r.local_file(run,"scope.facts.json")
    r.write_new(name,value)
    result={"status":"REVIEW_REQUIRED","file":name.name,"sha256":r.digest(name),
            "features":len(value["required_features"]),"requirements":len(value["required_requirements"]),
            "assets":len(value["required_assets"]),"test_changes":len(value["test_changes"])}
    if action=="draft":
        # Draft must be completed by the actual independent reviewer.
        draft={key:spec[key] for key in ("schema_version","mode","catalog_sha256","scope","view",
                                      "feature_ids","requirement_ids","extra_inputs","asset_records")}
        if spec.get("baseline_run"):
            draft["baseline_run"]=spec["baseline_run"]
        draft.update(decision="PENDING",reviewer=None,provenance=None,unknowns_reviewed=False,
                     scope_complete=False,reason=None,evidence=None,evidence_sha256=None,
                     extra_input_sha256={name:r.digest(r.safe_path(root,name)) for name in spec["extra_inputs"]},
                     scope_facts_sha256=r.digest(name),
                     test_change_reviews=[{"path":path,**hashes,"decision":"PENDING","reason":None,
                           "evidence":None,"evidence_sha256":None,"assertions_reviewed":False,
                           "coverage_reviewed":False,"operation_reviewed":False}
                           for path,hashes in value["test_changes"].items()])
        path=r.local_file(run,"scope.review.template.json")
        r.write_new(path,draft)
        result["review_template"]=path.name
    return result


def bind_plan(root,run):
    """Bind completed real review to the pre-freeze plan; no automatic approval."""
    import assets
    r.require(not (run/"freeze.json").exists() and not (run/"gate.json").exists(),"cannot bind frozen plan")
    path=r.local_file(run,"plan.json")
    before=r.digest(path)
    plan=r.read_json(path)
    spec=plan["knowledge_binding"]
    spec["review_sha256"]=r.digest(r.local_file(run,spec["review"]))
    bound=assets.binding(root,run,plan)
    r.require(bound is not None and r.digest(path)==before,"plan changed during binding")
    data=json.dumps(plan,ensure_ascii=False,indent=2).encode("utf-8")+b"\n"
    r.atomic_bytes(path,data,preserve_mode=True)
    return {"status":"REVIEW_BOUND_NOT_FROZEN","scope_contract":bound["scope_contract"]["facts_sha256"]}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",nargs="?",choices=("facts","suggest","draft","bind"),default="facts")
    p.add_argument("--root",default=".")
    p.add_argument("--run-id",required=True)
    args=p.parse_args()
    try:
        root=k.project(args.root)
        run=r.run_directory(root,args.run_id)
        result=bind_plan(root,run) if args.action=="bind" else prepare(root,run,args.action)
        print(json.dumps(result,ensure_ascii=False))
        return 0
    except (OSError,ValueError,KeyError,TypeError,AttributeError,subprocess.SubprocessError) as e:
        print("BLOCKED: "+type(e).__name__,file=sys.stderr)
        return 2


if __name__=="__main__":
    sys.exit(main())
