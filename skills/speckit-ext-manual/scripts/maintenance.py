"""Reviewed history recovery, chapter metadata migration and resumable updates."""
import argparse
import difflib
import json
import os
from pathlib import Path
import subprocess
import sys

from manual import Manual, ID, heading_rows, safe, sha, stamp, read_json, jbytes, atomic, git

def require(ok, message):
    if not ok:
        raise ValueError(message)

def historic(m, ident, ref):
    require(isinstance(ident,str) and ID.fullmatch(ident), "invalid chapter ID")
    require(isinstance(ref,str) and ref and not ref.startswith("-"), "invalid Git revision")
    commit=git(m.project,"rev-parse","--verify","--end-of-options",ref+"^{commit}").decode().strip()
    root=m.root.relative_to(m.project).as_posix()
    reg=json.loads(git(m.project,"show",commit+":"+root+"/registry.json"))
    entry=reg["chapters"][ident]
    require(entry["source"]=="chapters/"+ident+".md","unexpected historic chapter source")
    data=git(m.project,"show",commit+":"+root+"/"+entry["source"])
    require(sha(data)==entry["sha256"],"historic chapter hash mismatch")
    return commit, entry, data

def historic_assets(m, commit, data):
    from manual import LINK
    from manual_assets import image_targets, reviewed_asset_name
    result = {}
    root = m.root.relative_to(m.project).as_posix()
    images=set(image_targets(data.decode("utf-8")))
    require(all(x.startswith("assets/") for x in images),"historical image reference must be local")
    for raw in {x.split("#",1)[0] for x in LINK.findall(data.decode("utf-8")) if x.startswith("assets/")}:
        asset = safe(m.root,raw)
        original = git(m.project,"show",commit+":"+root+"/"+raw)
        digest=sha(original)
        current=sha(asset.read_bytes()) if asset.is_file() else None
        target=raw if current==digest else reviewed_asset_name(original,asset.suffix)
        result[raw]={"historic_sha256":digest,"current_sha256":current,"target":target,
                     "kind":"image" if raw in images else "attachment"}
    return result

def compare(m, ident, ref):
    commit, entry, data=historic(m,ident,ref)
    path=safe(m.root,entry["source"])
    current=path.read_bytes() if path.is_file() else b""
    diff="".join(difflib.unified_diff(current.decode("utf-8").splitlines(keepends=True),
                data.decode("utf-8").splitlines(keepends=True),fromfile="current",tofile=commit))
    return {"status":"REVIEW_REQUIRED","id":ident,"commit":commit,"historic_sha256":sha(data),
            "current_sha256":sha(current) if path.is_file() else None,"diff":diff,
            "assets":historic_assets(m,commit,data)}

def restore(m, plan):
    require(plan.get("approved") is True and plan.get("reason"),"restore requires explicit approval and reason")
    ident=plan["id"]
    commit,entry,data=historic(m,ident,plan["commit"])
    require(commit==plan["commit"] and sha(data)==plan["historic_sha256"],"reviewed historic version mismatch")
    current=m.registry()["chapters"].get(ident)
    path=safe(m.root,entry["source"])
    before=path.read_bytes() if path.is_file() else None
    require((sha(before) if before is not None else None)==plan.get("current_sha256"),
            "current chapter changed since review")
    require(bool(current)==(before is not None),"registry/source mismatch")
    # Preserve shared current images; recover prior bytes to immutable new paths.
    from manual_assets import rewrite_references
    reviewed=historic_assets(m,commit,data)
    require(reviewed==plan.get("assets",{}),"historic asset state changed since review")
    mapping={}
    assets={}
    for raw,item in reviewed.items():
        if item["historic_sha256"]==item["current_sha256"]:
            continue
        require(plan.get("restore_assets") is True and plan.get("image_privacy_reviewed" if item["kind"]=="image" else "attachment_privacy_reviewed") is True,
                "historic asset recovery requires explicit approval and privacy review")
        original=git(m.project,"show",commit+":"+m.root.relative_to(m.project).as_posix()+"/"+raw)
        require(sha(original)==item["historic_sha256"],"historic image changed")
        mapping[raw]=item["target"]
        assets[item["target"]]=original
    content=rewrite_references(data.decode("utf-8"),mapping)
    # Non-image local assets still require separate reviewed recovery.
    from manual import LINK
    for link in LINK.findall(content):
        raw=link.split("#",1)[0]
        if raw.startswith("assets/") and raw not in assets and raw not in reviewed:
            asset=safe(m.root,raw)
            hist=git(m.project,"show",commit+":"+m.root.relative_to(m.project).as_posix()+"/"+raw)
            require(asset.is_file() and sha(asset.read_bytes())==sha(hist),"historic non-image asset differs")
    change={"id":ident,"action":"update" if current else "add","entry":entry,
            "markdown":content,"reason":"restore "+commit+": "+plan["reason"]}
    if current:
        change.update(expected_sha256=sha(before),human_edit_reviewed=plan.get("human_edit_reviewed") is True)
    result=m.apply({"changes":[change]},assets=assets)
    result["restored_commit"]=commit
    return result

def migrate(m, plan):
    """Move/rename a chapter's logical grouping while keeping its stable public ID."""
    require(plan.get("approved") is True and plan.get("reason"),"migration requires reviewed reason")
    ident=plan["id"]
    require(ID.fullmatch(ident),"invalid chapter ID")
    entry=dict(m.registry()["chapters"][ident])
    source=safe(m.root,entry["source"])
    data=source.read_bytes()
    require(plan.get("expected_sha256")==sha(data)==entry["sha256"],"source changed; review first")
    fields=plan["metadata"]
    require(isinstance(fields,dict) and fields and set(fields)<=set(("module","title","role","lang","specs","routes","version","release","code_ref")),
            "unsupported migration fields")
    entry.update(fields)
    # A rename may change display headings, but all existing heading IDs must remain.
    original=data.decode("utf-8")
    replacement=plan.get("markdown",original)
    require({h[3] for h in heading_rows(original)}<={h[3] for h in heading_rows(replacement)},
            "migration would invalidate existing heading links; retain explicit heading IDs")
    return m.apply({"changes":[{"id":ident,"action":"update","entry":entry,
        "markdown":replacement,"expected_sha256":sha(data),
        "reason":"migration: "+plan["reason"]}]})

def state(m, ident):
    reg=m.registry()["chapters"].get(ident)
    p=safe(m.root,"chapters/"+ident+".md")
    return {"entry":reg,"sha256":sha(p.read_bytes()) if p.is_file() else None}

def desired(change):
    if change["action"]=="remove":
        return {"entry":None,"sha256":None}
    entry=dict(change["entry"])
    digest=sha(change["markdown"].encode("utf-8"))
    entry.update(source="chapters/"+change["id"]+".md",sha256=digest)
    return {"entry":entry,"sha256":digest}

def run_batch(m, plan):
    """Resume explicitly reviewed, independent chapter changes; no automatic browser replay."""
    run_id=plan["run_id"]
    require(isinstance(run_id,str) and ID.fullmatch(run_id),"invalid batch run ID")
    require(plan.get("reviewed") is True,"batch requires reviewed plan")
    changes=plan["changes"]
    require(isinstance(changes,list) and changes,"empty batch")
    ids=[c["id"] for c in changes]
    require(all(isinstance(i,str) and ID.fullmatch(i) for i in ids) and len(ids)==len(set(ids)),
            "invalid or duplicate chapter ID")
    require(all(c["action"] in ("add","update","remove") for c in changes),"unsupported batch action")
    directory=safe(m.meta,"batches/"+run_id)
    directory.mkdir(parents=True,exist_ok=True)
    lock=safe(directory,"batch.lock")
    fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
    os.close(fd)
    journal=safe(directory,"journal.json")
    try:
        fingerprint=m.snapshot()
        config=sha(jbytes(m.cfg))
        plan_hash=sha(jbytes(plan))
        if journal.exists():
            record=read_json(journal)
            require(record["plan_sha256"]==plan_hash and record["snapshot"]==fingerprint and
                    record["config_sha256"]==config,"batch plan, project or configuration changed")
        else:
            record={"run_id":run_id,"plan_sha256":plan_hash,"snapshot":fingerprint,
                    "config_sha256":config,"status":"RUNNING","items":{},
                    "created_at":stamp()}
            for c in changes:
                record["items"][c["id"]]={"status":"PENDING","before":state(m,c["id"]),"attempts":0}
            atomic(journal,jbytes(record))
        # Completed work must still match; never silently skip modified chapters.
        for c in changes:
            item=record["items"][c["id"]]
            if item["status"]=="DONE":
                require(state(m,c["id"])==desired(c),"completed chapter changed; review new plan")
        for c in changes:
            ident=c["id"]
            item=record["items"][ident]
            if item["status"]=="DONE":
                continue
            require(m.snapshot()==fingerprint,"project changed during batch")
            now=state(m,ident)
            # A prior interrupted write may have completed before checkpoint persistence.
            if item["status"] in ("RUNNING","FAILED") and now==desired(c):
                item.update(status="DONE",finished_at=stamp(),recovered=True)
                atomic(journal,jbytes(record))
                continue
            require(now==item["before"],"chapter changed since batch preparation: "+ident)
            item.update(status="RUNNING",attempts=item["attempts"]+1,started_at=stamp())
            record["status"]="RUNNING"
            atomic(journal,jbytes(record))
            try:
                m.apply({"changes":[c]})
                require(state(m,ident)==desired(c),"chapter output mismatch")
                item.update(status="DONE",finished_at=stamp())
            except (OSError,ValueError,KeyError,TypeError) as exc:
                # Error type only: logs must not record chapter content or secrets.
                item.update(status="FAILED",error_type=type(exc).__name__,finished_at=stamp())
                record["status"]="PARTIAL" if any(x["status"]=="DONE" for x in record["items"].values()) else "BLOCKED"
                atomic(journal,jbytes(record))
                return record
            atomic(journal,jbytes(record))
        record.update(status="COMPLETED",finished_at=stamp())
        atomic(journal,jbytes(record))
        return record
    finally:
        lock.unlink(missing_ok=True)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--project",default=".")
    sub=p.add_subparsers(dest="command",required=True)
    compare_p=sub.add_parser("compare")
    compare_p.add_argument("--id",required=True)
    compare_p.add_argument("--ref",required=True)
    for action in ("restore","migrate","batch"):
        q=sub.add_parser(action)
        q.add_argument("--plan",required=True)
    a=p.parse_args()
    journal=None
    try:
        m=Manual(a.project)
        if a.command!="compare":
            from runlog import RunLog
            journal=RunLog(m,a.command)
        if a.command=="compare":
            result=compare(m,a.id,a.ref)
        else:
            result={"restore":restore,"migrate":migrate,"batch":run_batch}[a.command](m,read_json(Path(a.plan)))
        if journal:
            result["execution_log"]=journal.finish(result.get("status","COMPLETED"),result)
        print(json.dumps(result,ensure_ascii=False,indent=2))
        return 2 if result["status"] in ("PARTIAL","BLOCKED") else 0
    except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError) as exc:
        if journal:
            journal.finish("BLOCKED",error=exc)
        print(json.dumps({"status":"BLOCKED","error_type":type(exc).__name__},ensure_ascii=False),file=sys.stderr)
        return 2

if __name__=="__main__":
    sys.exit(main())
