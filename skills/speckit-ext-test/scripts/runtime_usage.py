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
import subprocess
import tempfile
import zipfile
import browser_gate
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
        k.fields(row,("adapter","job_sha256","http","sqlite"),("tcp",))
        job=jobs[key]
        argv=job["argv"]
        r.require(row["job_sha256"]==canonical(job),"runtime target review not bound to exact job")
        if row["adapter"]=="playwright-trace":
            out[key]=browser_contract(plan,job,row,components)
            continue
        if row["adapter"]=="java-jfr":
            out[key]=java_contract(job,row,components)
            continue
        r.require("tcp" not in row,"unsupported Python TCP mapping")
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


def peer(host,port):
    address=ipaddress.ip_address(host)
    if isinstance(address,ipaddress.IPv6Address) and address.ipv4_mapped:
        address=address.ipv4_mapped
    r.require(address.is_loopback and type(port) is int and 1<=port<=65535,
              "only reviewed loopback peer supported")
    return [str(address),port]


def origin(url):
    scheme,host,port,_=browser_gate.endpoint(url)
    r.require(scheme=="http","only reviewed local HTTP supported")
    return peer(host,port)


def browser_contract(plan,job,row,components):
    r.require(row["sqlite"]=={} and "tcp" not in row and plan["browser"]["required"],
              "browser trace adapter cannot prove direct DB or nonbrowser work")
    ids=k.refs(row["http"],set(components),True)
    r.require(all(components[x]["kind"] in {"frontend","backend"} for x in ids),
              "browser targets must be frontend/backend")
    sockets={cid:origin(components[cid]["url"]) for cid in ids}
    entries=[x for x in plan["browser"]["cases"] if x["job"]==job["id"]]
    r.require(entries and job.get("junit"),"browser trace adapter requires native mapped cases")
    all_cases={x["case"] for group in ("requirements","scenarios","regressions")
               for refs in plan[group].values() for x in refs if x["job"]==job["id"]}
    r.require(all_cases<={x["case"] for x in entries},"nonbrowser native cases require separate adapter/job")
    required=set()
    for item in entries:
        for role,url in [("frontend",item["page_url"])]+[("backend",a["url"]) for a in item["api_requests"]]:
            matching={cid for cid in ids if components[cid]["kind"]==role and sockets[cid]==origin(url)}
            r.require(len(matching)==1,"browser case endpoint lacks unique reviewed role/peer")
            required.update(matching)
    r.require(required==ids,"declared browser target not covered by actual case plan")
    return {"adapter":"playwright-trace","job_sha256":row["job_sha256"],"http":sockets,
            "sqlite":{},"cases":entries,"junit":job["junit"],
            "roles":{i:components[i]["kind"] for i in ids},
            "helper_sha256":r.digest(Path(__file__).resolve()),
            "browser_helper_sha256":r.digest(Path(browser_gate.__file__).resolve())}


def java_contract(job,row,components):
    r.require(row["sqlite"]=={},"JFR cannot prove local SQLite file identity")
    argv=job["argv"]
    exe=Path(argv[0])
    r.require(exe.is_absolute() and exe.is_file() and exe.name.lower() in {"java","java.exe"},
              "JFR requires actual absolute Java executable; no Maven/Gradle launcher")
    exe=exe.resolve()
    jfr=exe.parent/("jfr.exe" if os.name=="nt" else "jfr")
    r.require(jfr.is_file(),"JDK with JFR CLI required")
    # Refuse alternative JVM recording configuration, agents, and argument
    # files. Trusted single-JVM project tests only; no subprocess observation.
    r.require(len(argv)>1 and not any(a.startswith(("@","-XX:StartFlightRecording","-XX:FlightRecorderOptions",
                                                   "-javaagent","-agentlib","-agentpath","-XX:-FlightRecorder"))
                                       for a in argv[1:]),"unsupported JVM recording/argument override")
    r.require(not any(os.environ.get(x) for x in ("JAVA_TOOL_OPTIONS","JDK_JAVA_OPTIONS","_JAVA_OPTIONS")),
              "unreviewed inherited JVM options")
    ids=k.refs(row["http"],set(components))
    sockets={}
    for cid in ids:
        r.require(components[cid]["kind"] in {"frontend","backend","worker","cli"},"invalid Java HTTP component")
        sockets[cid]=origin(components[cid]["url"])
    tcp=row.get("tcp",{})
    r.require(isinstance(tcp,dict) and set(tcp)<=set(components) and not set(tcp)&set(ids),
              "invalid Java TCP target")
    for cid,value in tcp.items():
        r.require(components[cid]["kind"]=="database" and isinstance(value,list) and len(value)==2,
                  "explicit database TCP peer required")
        sockets[cid]=peer(*value)
    r.require(sockets and len({tuple(v) for v in sockets.values()})==len(sockets),"missing or ambiguous Java peers")
    settings=Path(__file__).resolve().parent.parent/"assets"/"runtime-sockets.jfc"
    return {"adapter":"java-jfr","job_sha256":row["job_sha256"],"http":sockets,"sqlite":{},
            "java":str(exe),"java_sha256":r.digest(exe),"jfr":str(jfr),"jfr_sha256":r.digest(jfr),
            "settings":str(settings),"settings_sha256":r.digest(settings),
            "helper_sha256":r.digest(Path(__file__).resolve())}


def browser_counts(policy,run):
    import verify
    native=verify.parse_junit(r.local_file(run,policy["junit"]))
    r.require(set(native)=={x["case"] for x in policy["cases"]},"unobserved or missing native browser testcase")
    counts={}
    for item in policy["cases"]:
        trace=r.local_file(run,item["trace"])
        # Validate successful full browser interaction when native PASS; failed
        # cases still need the available network evidence for diagnosis.
        if native[item["case"]]=="PASS":
            browser_gate.inspect_trace(trace,item)
        with zipfile.ZipFile(trace) as archive:
            r.require(len(archive.infolist())<=50000,"browser trace archive too large")
            records=[]
            for event in browser_gate.trace_records(archive,".network"):
                if event.get("type")!="resource-snapshot":
                    continue
                snap=event["snapshot"]
                request=snap["request"]
                response=snap["response"]
                url=request.get("url","")
                if not url.startswith(("http://","https://")):
                    continue
                target=origin(url)
                r.require(target in policy["http"].values(),"unreviewed browser network origin")
                r.require(not snap.get("_wasFulfilled") and not response.get("_fromServiceWorker")
                          and not response.get("fromServiceWorker"),"simulated or intercepted browser response")
                # A browser request URL is not proof of the connected peer.
                # Require actual server address + port for evidence used here.
                try:
                    connected=peer(snap["serverIPAddress"],snap["_serverPort"])
                except (KeyError,TypeError,ValueError):
                    continue
                r.require(connected==target,"browser response peer differs from reviewed target")
                records.append((request.get("method"),browser_gate.endpoint(url),response.get("status")))
            expected=[("frontend","GET",item["page_url"],None)]
            expected.extend(("backend",x["method"],x["url"],x["status"]) for x in item["api_requests"])
            for role,method,url,status in expected:
                cid=next(x for x,y in policy["http"].items() if y==origin(url) and policy["roles"][x]==role)
                matches=[x for x in records if x[0]==method and x[1]==browser_gate.endpoint(url)
                         and type(x[2]) is int and (200<=x[2]<400 if status is None else x[2]==status)]
                r.require(matches,"browser case lacks actual peer and planned response evidence")
                counts[cid]=counts.get(cid,0)+len(matches)
    return counts


def recording_name(job_id):
    return job_id+".target.jfr"


def java_counts(policy,run,key):
    path=r.local_file(run,recording_name(key))
    r.require(0<path.stat().st_size<=32*1024*1024,"missing or oversized native JFR")
    tool=Path(policy["jfr"])
    r.require(r.digest(tool)==policy["jfr_sha256"],"JFR CLI changed")
    # Filter native recording through the reviewed JDK CLI, no self-reported
    # target JSON from the test. Bound parser output and retain binary evidence.
    with tempfile.TemporaryFile() as output:
        proc=subprocess.run([str(tool),"print","--json","--events","jdk.SocketRead,jdk.SocketWrite",str(path)],
                            stdout=output,stderr=subprocess.DEVNULL,stdin=subprocess.DEVNULL,timeout=60,check=False)
        r.require(proc.returncode==0 and output.tell()<=32*1024*1024,"native JFR decoding failed or oversized")
        output.seek(0)
        data=json.load(output)
    reads={}; writes={}
    for event in data["recording"]["events"]:
        values=event["values"]
        kind=event["type"]
        size=values["bytesRead"] if kind=="jdk.SocketRead" else values["bytesWritten"]
        if size<=0:
            continue
        target=peer(values["address"],values["port"])
        ids=[cid for cid,x in policy["http"].items() if x==target]
        r.require(len(ids)==1,"unreviewed Java socket peer")
        counts=reads if kind=="jdk.SocketRead" else writes
        counts[ids[0]]=counts.get(ids[0],0)+1
    r.require(set(reads)==set(writes)==set(policy["http"]),"Java peer lacks observed positive read and write")
    return {cid:reads[cid]+writes[cid] for cid in reads}


def capture(policy,run,key):
    if policy["adapter"]=="python-audit":
        return
    if policy["adapter"]=="playwright-trace":
        counts=browser_counts(policy,run)
    elif policy["adapter"]=="java-jfr":
        counts=java_counts(policy,run,key)
    else:
        raise ValueError("unknown target adapter")
    r.write_new(r.local_file(run,filename(key)),{"schema_version":1,"policy_sha256":canonical(policy),
                "observed":counts,"violations":[]})


def filename(job_id):
    return job_id+".target-usage.json"


def command(job,run,policy):
    path=r.local_file(run,filename(job["id"]))
    r.require(not path.exists(),"stale runtime target observation")
    r.require(policy["job_sha256"]==canonical(job),"runtime target command changed")
    if policy["adapter"]=="playwright-trace":
        return job["argv"]
    if policy["adapter"]=="java-jfr":
        recording=r.local_file(run,recording_name(job["id"]))
        r.require(not recording.exists(),"stale JFR evidence")
        settings=policy["settings"]
        r.require("," not in settings and "," not in str(recording),"unsupported JFR path contains comma")
        return [policy["java"],"-XX:StartFlightRecording=settings="+settings+",filename="+str(recording)+",dumponexit=true,maxsize=32m",
                *job["argv"][1:]]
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
    if policy["adapter"]=="playwright-trace":
        r.require(counts==browser_counts(policy,path.parent),"browser target projection differs from native trace")
    elif policy["adapter"]=="java-jfr":
        key=path.name.removesuffix(".target-usage.json")
        r.require(counts==java_counts(policy,path.parent,key),"Java target projection differs from native recording")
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
