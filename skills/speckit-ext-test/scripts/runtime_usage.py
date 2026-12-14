#!/usr/bin/env python3
"""Observed connection targets for reviewed in-process Python native jobs.

CPython audit events show actual attempted socket and SQLite connections.
This is an integrity aid for trusted test code, not a sandbox or proof of
successful business queries, subprocesses, C-extension I/O or remote DB identity.
"""
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import runpy
import sys
import traceback
import urllib.parse

import knowledge as k
import reconcile as r


def canonical(value):
    return r.sha(json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode())


def file_identity(path):
    st=path.stat()
    return [st.st_dev,st.st_ino]


def contract(root,plan,spec):
    rows=spec.get("job_targets")
    jobs={j["id"]:j for j in plan["jobs"]}
    components={c["id"]:c for c in spec["components"]}
    r.require(isinstance(rows,dict) and set(rows)==set(jobs),
              "runtime target use requires an explicit supported adapter for every job")
    out={}
    for key,row in rows.items():
        k.fields(row,("adapter","job_sha256","http","sqlite"))
        job=jobs[key]
        argv=job["argv"]
        r.require(row["adapter"]=="python-audit" and len(argv)>=3 and
                  Path(argv[0]).is_absolute() and Path(argv[0]).resolve()==Path(sys.executable).resolve() and
                  argv[1] in {"-c","-m"},"unsupported runtime target adapter; actual native evidence required")
        r.require(row["job_sha256"]==canonical(job),"runtime target review not bound to exact job")
        http=k.refs(row["http"],set(components))
        sqlite=row["sqlite"]
        r.require(isinstance(sqlite,dict) and set(sqlite)<=set(components) and (http or sqlite),
                  "runtime job has no reviewed direct connection target")
        sockets={}
        for cid in sorted(http):
            c=components[cid]
            r.require(c["kind"] in {"frontend","backend","worker","cli"},"HTTP target is not an application component")
            u=urllib.parse.urlsplit(c["url"])
            sockets[cid]=[str(ipaddress.ip_address(u.hostname)),u.port]
        r.require(len({tuple(x) for x in sockets.values()})==len(sockets),"ambiguous HTTP targets")
        databases={}
        for cid,name in sorted(sqlite.items()):
            r.require(components[cid]["kind"]=="database","direct SQLite target is not a database component")
            p=r.safe_path(root,name)
            r.require(p.is_file() and p.resolve()==p and p.stat().st_nlink==1 and
                      p.suffix.lower() in {".db",".sqlite",".sqlite3"},"unsupported SQLite target")
            databases[cid]={"path":str(p),"identity":file_identity(p)}
        r.require(len({x["path"] for x in databases.values()})==len(databases),"ambiguous SQLite targets")
        out[key]={"adapter":"python-audit","job_sha256":row["job_sha256"],"http":sockets,
                  "sqlite":databases,"helper_sha256":r.digest(Path(__file__).resolve())}
    return out


def filename(job_id):
    return job_id+".target-usage.json"


def command(job,run,policy):
    path=r.local_file(run,filename(job["id"]))
    r.require(not path.exists(),"stale runtime target observation")
    r.require(policy["job_sha256"]==canonical(job),"runtime target command changed")
    return [job["argv"][0],str(Path(__file__).resolve()),str(path),
            json.dumps(policy,separators=(",",":")),*job["argv"][1:]]


def validate(policy,path):
    data=r.read_json(path)
    expected=set(policy["http"])|set(policy["sqlite"])
    r.require(set(data)=={"schema_version","policy_sha256","observed","violations"} and
              data["schema_version"]==1 and data["policy_sha256"]==canonical(policy),
              "runtime target observation identity mismatch")
    r.require(data["violations"]==[],"runtime target use includes unreviewed connection or subprocess")
    counts=data["observed"]
    r.require(isinstance(counts,dict) and set(counts)==expected and
              all(type(v) is int and v>0 for v in counts.values()),
              "runtime target use lacks actual connection observations")
    return True


def audit_job(path,policy,argv):
    observed={}
    violations=set()
    sockets={tuple(v):key for key,v in policy["http"].items()}
    databases={v["path"]:(key,v["identity"]) for key,v in policy["sqlite"].items()}

    def reject(kind):
        violations.add(kind)
        raise RuntimeError("unreviewed runtime target: "+kind)

    def count(key):
        observed[key]=observed.get(key,0)+1

    def hook(event,args):
        if event=="socket.connect":
            address=args[1]
            try:
                target=(str(ipaddress.ip_address(address[0])),address[1])
                key=sockets.get(target)
            except (ValueError,TypeError,IndexError):
                key=None
            if key is None:
                reject("socket")
            count(key)
        elif event=="sqlite3.connect":
            try:
                raw=os.fsdecode(os.fspath(args[0]))
                dest=Path(raw)
                p=(Path.cwd()/dest).absolute() if not dest.is_absolute() else dest
                row=databases.get(str(p.resolve()))
                if raw.startswith("file:") or p.resolve()!=p or row is None or file_identity(p)!=row[1]:
                    reject("sqlite")
                count(row[0])
            except (OSError,ValueError,TypeError):
                reject("sqlite")
        elif event in {"subprocess.Popen","os.system","os.posix_spawn","os.exec","os.fork","os.spawn"}:
            reject("subprocess")

    # Match native Python -c/-m module resolution and preserve ordinary exit codes.
    sys.path[0]=str(Path.cwd())
    sys.addaudithook(hook)
    code=0
    try:
        if argv[0]=="-c":
            sys.argv=["-c",*argv[2:]]
            scope={"__name__":"__main__","__package__":None,"__spec__":None}
            exec(compile(argv[1],"<string>","exec"),scope,scope)
        elif argv[0]=="-m":
            sys.argv=[argv[1],*argv[2:]]
            runpy.run_module(argv[1],run_name="__main__",alter_sys=True)
        else:
            raise ValueError("unsupported native invocation")
    except SystemExit as exc:
        code=exc.code if isinstance(exc.code,int) else 0 if exc.code is None else 1
        if exc.code is not None and not isinstance(exc.code,int):
            print(exc.code,file=sys.stderr)
    except BaseException:
        traceback.print_exc()
        code=1
    finally:
        with path.open("x",encoding="utf-8") as f:
            json.dump({"schema_version":1,"policy_sha256":canonical(policy),
                       "observed":observed,"violations":sorted(violations)},f,sort_keys=True)
    return code


if __name__=="__main__":
    sys.exit(audit_job(Path(sys.argv[1]),json.loads(sys.argv[2]),sys.argv[3:]))
