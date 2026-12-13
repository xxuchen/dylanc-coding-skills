"""Resumable export by format. Completed deliveries remain immutable and checked."""
import os
from pathlib import Path

from manual import ID,safe,sha,jbytes,atomic,read_json,stamp

def require(ok,message):
    if not ok:
        raise ValueError(message)

def files_hashes(root):
    result={}
    for p in sorted(root.rglob("*")):
        if p.is_symlink():
            raise ValueError("symlink in delivery output")
        if p.is_file():
            result[p.relative_to(root).as_posix()]=sha(p.read_bytes())
    return result

def manifest_check(m,relative,output,fmt,frozen):
    path=safe(m.project,relative)
    require(path.name=="manifest.json" and path.is_relative_to(safe(m.meta,"delivery-reviews")),
            "invalid delivery manifest")
    value=read_json(path)
    require(value.get("output")==output.relative_to(m.project).as_posix() and
            value.get("format")==fmt and value.get("files")==files_hashes(output) and
            value.get("snapshot")==frozen["snapshot"] and value.get("config_sha256")==frozen["config_sha256"] and
            value.get("chapters")=={k:v["chapter"]["sha256"] for k,v in frozen["entries"].items()} and
            value.get("evidence")=={k:v["evidence_sha256"] for k,v in frozen["entries"].items()} and
            value.get("chapter_metadata_sha256")==frozen["metadata_sha256"] and
            value.get("revision_sha256")==frozen["revision_sha256"] and
            value.get("test_scope")==frozen["test_scope"],"delivery manifest does not match checkpoint")
    return sha(path.read_bytes())

def inputs(m, selected, formats, package, test_scope):
    result,_=m.verify(selected,test_scope)
    require(result["status"]=="EVIDENCE_PRESENT","manual evidence invalid; review before export")
    entries={}
    for ident,entry in selected.items():
        evidence=safe(m.meta,"evidence/"+ident+".json")
        entries[ident]={"chapter":entry,"evidence_sha256":sha(evidence.read_bytes())}
    return {"snapshot":m.snapshot(),"config_sha256":sha(jbytes(m.cfg)),
            "entries":entries,"metadata_sha256":sha(jbytes(selected)),
            "revision_sha256":sha(m.revisions(selected).encode("utf-8")),"formats":formats,"package":package,
            "test_scope":list(test_scope) if test_scope else None}

def run(m, selected, formats, package, test_scope, run_id):
    require(isinstance(run_id,str) and ID.fullmatch(run_id),"invalid export run ID")
    directory=safe(m.meta,"exports/"+run_id)
    directory.mkdir(parents=True,exist_ok=True)
    lock=safe(directory,"export.lock")
    fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
    os.close(fd)
    path=safe(directory,"journal.json")
    try:
        frozen=inputs(m,selected,formats,package,test_scope)
        if path.exists():
            record=read_json(path)
            require(record["inputs"]==frozen,"export inputs changed; start a new reviewed run")
        else:
            record={"run_id":run_id,"inputs":frozen,"created_at":stamp(),"status":"RUNNING",
                    "formats":{fmt:{"status":"PENDING","attempts":0} for fmt in formats}}
            atomic(path,jbytes(record))
        for fmt in formats:
            item=record["formats"][fmt]
            if item["status"]=="DONE":
                output=safe(m.project,item["path"])
                require(output.is_relative_to(m.dist) and output!=m.dist and output.is_dir() and
                        files_hashes(output)==item["hashes"],"completed delivery changed; start a new run")
                require(manifest_check(m,item["manifest"],output,fmt,frozen)==item["manifest_sha256"],
                        "completed delivery manifest changed; start a new run")
        for fmt in formats:
            item=record["formats"][fmt]
            if item["status"]=="DONE":
                continue
            require(inputs(m,selected,formats,package,test_scope)==frozen,"export inputs changed during run")
            item.update(status="RUNNING",attempts=item["attempts"]+1,started_at=stamp())
            record["status"]="RUNNING"
            atomic(path,jbytes(record))
            try:
                result=m.export(selected,fmt,package,test_scope)
                require(result["status"]=="EXPORTED_PENDING_RENDER_REVIEW","export blocked")
                output=Path(result["path"]).resolve()
                require(output.is_relative_to(m.dist) and output!=m.dist and output.is_dir(),"invalid export path")
                require(inputs(m,selected,formats,package,test_scope)==frozen,"export inputs changed during rendering")
                manifest=result["manifest"]
                digest=manifest_check(m,manifest,output,fmt,frozen)
                item.update(status="DONE",path=output.relative_to(m.project).as_posix(),
                            manifest=manifest,manifest_sha256=digest,
                            hashes=files_hashes(output),finished_at=stamp())
            except Exception as exc:
                item.update(status="FAILED",error_type=type(exc).__name__,finished_at=stamp())
                record["status"]="PARTIAL" if any(i["status"]=="DONE" for i in record["formats"].values()) else "BLOCKED"
                atomic(path,jbytes(record))
                return record
            atomic(path,jbytes(record))
        record.update(status="EXPORTED_PENDING_RENDER_REVIEW",finished_at=stamp())
        atomic(path,jbytes(record))
        return record
    finally:
        lock.unlink(missing_ok=True)
