#!/usr/bin/env python3
"""Foreground runtime session. Own direct Popen handles only; never kill by PID."""
import argparse
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import urllib.parse

import knowledge as k
import reconcile as r
import runtime
import fixture_data
import sqlite3
import verify


def windows_listeners():
    """Read Windows TCP listener tables; no PID-based termination or port probing.
    Inspect both families conservatively (dual-stack listeners may occupy either).
    """
    import ctypes
    from ctypes import wintypes
    DWORD=ctypes.c_uint32
    class Row4(ctypes.Structure):
        _fields_=[(name,DWORD) for name in ("state","local_addr","local_port","remote_addr","remote_port","pid")]
    class Row6(ctypes.Structure):
        _fields_=[("local_addr",ctypes.c_ubyte*16),("local_scope",DWORD),("local_port",DWORD),
                  ("remote_addr",ctypes.c_ubyte*16),("remote_scope",DWORD),("remote_port",DWORD),
                  ("state",DWORD),("pid",DWORD)]
    fn=ctypes.WinDLL("iphlpapi.dll").GetExtendedTcpTable
    fn.argtypes=[ctypes.c_void_p,ctypes.POINTER(DWORD),wintypes.BOOL,DWORD,DWORD,DWORD]
    fn.restype=DWORD
    ports=set()
    for family,record in ((socket.AF_INET,Row4),(socket.AF_INET6,Row6)):
        size=DWORD(0)
        rc=fn(None,ctypes.byref(size),False,family,3,0)
        r.require(rc in (0,122),"Windows TCP listener table unavailable")
        for attempt in range(4):
            r.require(4<=size.value<=32*1024*1024,"invalid Windows listener table size")
            buf=ctypes.create_string_buffer(size.value)
            rc=fn(buf,ctypes.byref(size),False,family,3,0)
            if rc==122:
                continue
            r.require(rc==0,"Windows TCP listener table read failed")
            count=DWORD.from_buffer_copy(buf.raw[:4]).value
            stride=ctypes.sizeof(record)
            r.require(4+count*stride<=len(buf),"truncated Windows listener table")
            for i in range(count):
                row=record.from_buffer_copy(buf,4+i*stride)
                if row.state==2: # MIB_TCP_STATE_LISTEN
                    ports.add(socket.ntohs(row.local_port&0xffff))
            break
        else:
            raise ValueError("Windows listener table changed during inspection")
    return ports


def listening(url):
    u=urllib.parse.urlsplit(url)
    if os.name=="nt":
        return u.port in windows_listeners()
    try:
        with socket.create_connection((u.hostname,u.port),timeout=0.4):
            return True
    except ConnectionRefusedError:
        return False
    except OSError as exc:
        # Timeouts and other unknown socket states are not proof of a free port.
        raise ValueError("endpoint availability unknown") from exc


def stop(handles,components,run):
    result={}
    for cid,p,log in reversed(handles):
        try:
            if p.poll() is None:
                p.terminate()
                try:
                    p.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    p.kill()
                    p.wait(timeout=5)
        except (OSError,subprocess.SubprocessError):
            pass
        finally:
            log.close()
        closed=False
        if p.poll() is not None:
            end=time.monotonic()+3
            while time.monotonic()<end:
                try:
                    closed=not listening(components[cid]["url"])
                except ValueError:
                    break
                if closed:
                    break
                time.sleep(.1)
        result[cid]={"pid":p.pid,"exited":p.poll() is not None,"endpoint_closed":closed,
                     "log_sha256":r.digest(r.local_file(run,"runtime-"+cid+".log"))}
    return result


def session(root,run):
    plan=r.read_json(run/"plan.json")
    bound=runtime.contract(root,run,plan)
    r.require(bound is not None,"reviewed runtime binding required")
    components={c["id"]:c for c in bound["components"] if "launch" in c}
    r.require(components,"no foreground launch components")
    verify.plan_jobs(plan,run,root)
    verify.plan_review.validate(root,run,plan,verify.safe,verify.digest)
    verify.assets.binding(root,run,plan)
    import maintain
    maintain.plan_contract(root,run,plan)
    import diagnostic
    diagnostic.contract(root,run,plan)
    r.require(not any((run/name).exists() for name in ("freeze.json","gate.json","runtime.pending.json",
                  "runtime.session.json","runtime.cleanup.json")),"session already attempted")
    # Cross-run exclusion is conservative; no automatic recovery of orphan processes.
    with r.catalog_lock(root):
        directory=root/r.RUNS
        r.require(not any(p.is_file() for p in directory.glob("*/runtime.pending.json")),"unresolved workspace runtime session")
        r.require(len({urllib.parse.urlsplit(c["url"]).netloc for c in components.values()})==len(components),
                  "owned components cannot share listener")
        for c in components.values():
            r.require(not listening(c["url"]),"existing service occupies requested endpoint; do not kill or replace")
        pending=r.local_file(run,"runtime.pending.json")
        r.write_new(pending,{"contract_sha256":bound["contract_sha256"],"scope":"direct children only"})
    handles=[]
    status="BLOCKED"
    codes={}
    session_path=r.local_file(run,"runtime.session.json")
    error=None
    try:
        # All command arguments and executable hashes are part of reviewed contract.
        for cid,c in components.items():
            r.require(runtime.contract(root,run,plan)==bound,"runtime contract drift before launch")
            r.require(not listening(c["url"]),"endpoint occupied before launch")
            launch=c["launch"]
            cwd=root if launch["cwd"]=="." else k.direct(root,launch["cwd"])
            log=r.local_file(run,"runtime-"+cid+".log").open("xb")
            try:
                child=subprocess.Popen(launch["argv"],cwd=cwd,stdin=subprocess.DEVNULL,
                                       stdout=log,stderr=subprocess.STDOUT,shell=False)
            except BaseException:
                log.close()
                raise
            handles.append((cid,child,log))
        r.write_new(session_path,{"contract_sha256":bound["contract_sha256"],
                                "owners":{cid:p.pid for cid,p,_ in handles}})
        deadline=time.monotonic()+max(c["launch"]["startup_timeout"] for c in components.values())
        while True:
            r.require(all(p.poll() is None for _,p,_ in handles),"owned service exited during startup")
            try:
                runtime.observe(bound,run)
                break
            except (OSError,ValueError,KeyError,TypeError):
                r.require(time.monotonic()<deadline,"runtime readiness/identity timeout")
                time.sleep(.2)
        if "data_fixture" in bound:
            fixture_data.create(root,run,bound["data_fixture"],bound["contract_sha256"])
        command=[sys.executable,str(Path(verify.__file__).resolve()),"--root",str(root),"--run-id",run.name]
        # Run the existing verification runner; final semantic review and gate remain separate.
        def invoke(action,*extra):
            with r.local_file(run,"runtime-command-"+action+("-"+extra[-1] if extra else "")+".log").open("xb") as out:
                return subprocess.run([*command,action,*extra],stdin=subprocess.DEVNULL,
                                      stdout=out,stderr=subprocess.STDOUT,check=False).returncode
        r.require(invoke("freeze")==0,"strict freeze failed")
        for job in plan["jobs"]:
            r.require(all(p.poll() is None for _,p,_ in handles),"owned service exited before job")
            code=invoke("run","--job",job["id"])
            codes[job["id"]]=code
            if code not in (0,1):
                raise ValueError("job blocked; inspect original log")
        status="EXECUTED_REVIEW_REQUIRED"
    except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError,sqlite3.Error) as exc:
        error=type(exc).__name__
    finally:
        cleaned=stop(handles,components,run)
        complete=set(cleaned)==set(components) and all(x["exited"] and x["endpoint_closed"] for x in cleaned.values())
        data_status="NOT_APPLICABLE"
        if "data_fixture" in bound:
            data_status="NOT_CREATED"
            if (run/fixture_data.PENDING).exists():
                try:
                    r.require(complete,"process cleanup unconfirmed; preserve owned data")
                    data_status=fixture_data.cleanup(root,run,bound["data_fixture"],bound["contract_sha256"])["status"]
                except (OSError,ValueError,KeyError,TypeError,sqlite3.Error):
                    data_status="CLEANUP_UNCONFIRMED"
                    complete=False
            elif (run/fixture_data.CREATED).exists():
                data_status="CLEANUP_UNCONFIRMED"
                complete=False
        result={"status":"DIRECT_CHILDREN_STOPPED" if complete else "CLEANUP_UNCONFIRMED",
                "data_status":data_status,
                "session_sha256":r.digest(session_path) if session_path.is_file() else None,
                "components":cleaned,"note":"Only owned direct children, their reviewed endpoints and explicitly enabled fixture rows checked; no generic process-tree or business-data cleanup guarantee."}
        r.write_new(r.local_file(run,"runtime.cleanup.json"),result)
        # If partial startup succeeded but all started handles are confirmed stopped,
        # leave pending for explicit human inspection rather than guess.
        if complete:
            pending.unlink()
        else:
            status="BLOCKED"
    return {"status":status,"jobs":codes,"error":error,"cleanup":result["status"],
            "note":"Final independent review and strict gate still required. No PASS issued."}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=("session","cleanup-status"))
    p.add_argument("--root",default=".")
    p.add_argument("--run-id",required=True)
    args=p.parse_args()
    try:
        root=k.project(args.root)
        run=r.run_directory(root,args.run_id)
        if args.action=="cleanup-status":
            path=r.local_file(run,"runtime.cleanup.json")
            value={"status":"CLEANUP_RECORDED" if path.is_file() and not (run/"runtime.pending.json").exists() else "BLOCKED",
                   "note":"Read-only; no stale PID termination. Inspect actual resources."}
        else:
            value=session(root,run)
        print(json.dumps(value,ensure_ascii=False))
        return 2 if value["status"]=="BLOCKED" else 0
    except (OSError,ValueError,KeyError,TypeError,AttributeError,subprocess.SubprocessError) as exc:
        print(json.dumps({"status":"BLOCKED","error_type":type(exc).__name__}),file=sys.stderr)
        return 2


if __name__=="__main__":
    sys.exit(main())
