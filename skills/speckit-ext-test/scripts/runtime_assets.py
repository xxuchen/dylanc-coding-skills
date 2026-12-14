#!/usr/bin/env python3
"""Read-only Java/Vue runtime build candidate discovery and reviewed artifact checks.
No automatic commands, builds, installs, or deployment identity claims.
"""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
import urllib.request
import urllib.parse
import zipfile

import knowledge as k
import reconcile as r

MAX_ARTIFACT=128*1024*1024
MAX_INFO=128*1024


def jar_metadata(path):
    r.require(path.stat().st_size<=MAX_ARTIFACT,"JAR exceeds inspection bound")
    if not zipfile.is_zipfile(path):
        raise ValueError("invalid JAR archive")
    with zipfile.ZipFile(path) as z:
        names=z.namelist()
        candidates=[n for n in ("BOOT-INF/classes/git.properties","git.properties") if n in names]
        r.require(len(candidates)<=1,"ambiguous JAR git metadata")
        result={"boot_layout":any(n.startswith("BOOT-INF/classes/") for n in names)}
        if candidates:
            info=z.getinfo(candidates[0])
            r.require(info.file_size<=MAX_INFO and names.count(candidates[0])==1,"invalid JAR git metadata")
            raw=z.read(info).decode("utf-8")
            values=[]
            for line in raw.splitlines():
                key,sep,value=line.partition("=")
                if sep and key.strip() in {"git.commit.id","git.commit.id.full"}:
                    if re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?",value.strip()):
                        values.append(value.strip())
            if values and len(set(values))==1:
                result["git_commit"]=values[0]
        return result


def inspect(root):
    rows=[]
    for name in k.tracked_paths(root):
        p=Path(name)
        if p.name not in {"pom.xml","build.gradle","build.gradle.kts","package.json"}:
            continue
        path=k.direct(root,name)
        if not path.is_file():
            continue
        raw=k.read_bytes(path)
        if p.name=="package.json":
            data=json.loads(raw)
            deps=set(data.get("dependencies",{}))|set(data.get("devDependencies",{}))
            if not deps&{"vue","@vue/cli-service","vite"}:
                continue
            scripts=data.get("scripts",{})
            output=path.parent/"dist"
            build=[]
            if output.is_dir() and not output.is_symlink():
                for child in sorted(output.glob("assets/*"))[:100]:
                    if child.is_file() and not child.is_symlink() and child.suffix in {".js",".css"}:
                        r.require(child.resolve()==child and child.stat().st_size<=MAX_ARTIFACT,"unsafe or oversized asset")
                        build.append({"path":child.relative_to(root).as_posix(),"sha256":r.digest(child)})
            rows.append({"manifest":name,"manifest_sha256":r.sha(raw),"stack":"vue-vite-candidate",
                         "script_names":sorted(set(scripts)&{"dev","serve","build","preview","test"}),
                         "built_assets":build})
        else:
            output=path.parent/("target" if p.name=="pom.xml" else "build/libs")
            jars=[]
            if output.is_dir() and output.resolve()==output:
                for child in sorted(output.glob("*.jar"))[:30]:
                    if child.is_symlink() or not child.is_file() or child.stat().st_size>MAX_ARTIFACT:
                        continue
                    try:
                        metadata=jar_metadata(child)
                    except (ValueError,UnicodeError,zipfile.BadZipFile):
                        metadata={"inspection":"UNKNOWN"}
                    jars.append({"path":child.relative_to(root).as_posix(),"sha256":r.digest(child),**metadata})
            rows.append({"manifest":name,"manifest_sha256":r.sha(raw),"stack":"maven" if p.name=="pom.xml" else "gradle",
                         "jar_candidates":jars})
    return {"status":"DISCOVERY_ONLY","identity":"UNVERIFIED","modules":rows,
            "note":"Conventional build paths only. Review actual modules, commands, environment, and running targets; no build or launch performed."}


def validate(root,checks):
    import runtime
    r.require(isinstance(checks,list) and len(checks)<=50,"invalid build checks")
    ids=set()
    for row in checks:
        k.fields(row,("id","kind","url","artifact","artifact_sha256"),("git_commit",))
        key=k.ident(row["id"])
        r.require(key not in ids,"duplicate build check")
        ids.add(key)
        runtime.endpoint(row["url"])
        path=k.direct(root,row["artifact"])
        r.require(path.is_file() and path.stat().st_size<=MAX_ARTIFACT and r.digest(path)==row["artifact_sha256"],
                  "reviewed build artifact drift")
        if row["kind"]=="served_bytes":
            r.require("git_commit" not in row and path.suffix.lower() in {".js",".css",".html"},
                      "served asset must be reviewed static build artifact")
        elif row["kind"]=="spring_git":
            r.require(path.suffix.lower()==".jar" and jar_metadata(path).get("git_commit")==row.get("git_commit") and
                      row.get("git_commit")==r.head(root),"JAR commit metadata does not identify current HEAD")
        else:
            raise ValueError("unsupported build check")
    return checks


def observe(checks):
    import runtime
    import hashlib
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),runtime.NoRedirect())
    records={}
    for row in checks:
        req=urllib.request.Request(row["url"],headers={"Cache-Control":"no-cache","Accept-Encoding":"identity"})
        with opener.open(req,timeout=5) as response:
            r.require(response.status==200,"build evidence endpoint not successful")
            if row["kind"]=="served_bytes":
                h=hashlib.sha256()
                count=0
                while True:
                    block=response.read(64*1024)
                    if not block:
                        break
                    count+=len(block)
                    r.require(count<=MAX_ARTIFACT,"served artifact too large")
                    h.update(block)
                actual=h.hexdigest()
                r.require(actual==row["artifact_sha256"],"served artifact does not match actual build file")
            else:
                raw=response.read(MAX_INFO+1)
                r.require(len(raw)<=MAX_INFO and response.headers.get_content_type()=="application/json",
                          "invalid Spring info evidence")
                data=json.loads(raw)
                value=data["git"]["commit"]["id"]
                if isinstance(value,dict):
                    value=value.get("full")
                r.require(value==row["git_commit"],"running Spring commit metadata mismatch")
                actual=r.sha(value.encode())
        records[row["id"]]={"kind":row["kind"],"observed_sha256":actual}
    return records


def validate_observation(checks,records):
    r.require(isinstance(records,dict) and set(records)=={x["id"] for x in checks},"build observation missing")
    for row in checks:
        expected=row["artifact_sha256"] if row["kind"]=="served_bytes" else r.sha(row["git_commit"].encode())
        r.require(records[row["id"]]=={"kind":row["kind"],"observed_sha256":expected},"build observation mismatch")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=("inspect",))
    p.add_argument("--root",default=".")
    args=p.parse_args()
    try:
        print(json.dumps(inspect(k.project(args.root)),ensure_ascii=False,indent=2))
        return 0
    except (OSError,ValueError,TypeError,KeyError,AttributeError,subprocess.SubprocessError) as exc:
        print(json.dumps({"status":"BLOCKED","error_type":type(exc).__name__}),file=sys.stderr)
        return 2


if __name__=="__main__":
    sys.exit(main())
