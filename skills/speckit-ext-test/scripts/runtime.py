#!/usr/bin/env python3
"""Reviewed runtime identity checks; loopback HTTP only, no inferred environment safety."""
import argparse
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import subprocess
import sys
import urllib.request
import urllib.parse
import uuid
import knowledge as k
import reconcile as r

CONFIG=".specify/verification/config.json"
KINDS={"frontend","backend","database","worker","cli"}
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        raise ValueError("identity endpoint redirects are forbidden")

def canonical(x):
    return r.sha(json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode())

def endpoint(value):
    u=urllib.parse.urlsplit(value)
    r.require(u.scheme=="http" and u.hostname and u.port and not u.username and not u.password
              and not u.query and not u.fragment,"explicit loopback HTTP endpoint required")
    r.require(ipaddress.ip_address(u.hostname).is_loopback,"nonloopback endpoint requires separately supported adapter")
    return value

def contract(root,run,plan):
    spec=plan.get("runtime_binding")
    config_path=root/CONFIG
    configured=r.read_json(config_path) if config_path.is_file() else {}
    if spec is None:
        r.require(not configured.get("runtime_identity_required"),
                  "managed acceptance requires runtime identity binding")
        return None
    k.fields(spec,("schema_version","config_sha256","components","review","review_sha256","external_segments"))
    r.require(spec["schema_version"]==1,"unsupported runtime contract")
    r.require(config_path.resolve()==config_path and r.digest(config_path)==spec["config_sha256"],"runtime config drift")
    env=configured.get("environment",{})
    r.require(env.get("mode","development") in {"development","isolated-test"} and
              str(env.get("name","")).lower() not in {"prod","production","live"},"unsafe environment")
    if env.get("mode")=="isolated-test":
        r.require(env.get("approved") is True and bool(env.get("approval_reference")),"isolated environment approval missing")
    review_path=r.local_file(run,spec["review"])
    r.require(r.digest(review_path)==spec["review_sha256"],"runtime review changed")
    review=r.read_json(review_path)
    k.fields(review,("schema_version","contract_sha256","decision","reviewer","provenance","evidence","evidence_sha256","targets_reviewed","side_effects_reviewed"))
    r.require(review["schema_version"]==1 and review["decision"]=="APPROVED" and review["targets_reviewed"] is True and review["side_effects_reviewed"] is True,"runtime safety review missing")
    k.label(review["reviewer"]);k.label(review["provenance"])
    r.require(review["contract_sha256"]==canonical({a:b for a,b in spec.items() if a not in {"review","review_sha256"}}),"runtime review does not bind contract")
    evidence=r.local_file(run,review["evidence"])
    r.require(evidence!=review_path and evidence.stat().st_size>0 and r.digest(evidence)==review["evidence_sha256"],"runtime evidence missing")
    segments=spec["external_segments"]
    r.require(isinstance(segments,list),"external segments must be explicit")
    for s in segments:
        k.fields(s,("id","required_real","mode"))
        k.ident(s["id"])
        r.require(type(s["required_real"]) is bool and s["mode"] in {"sandbox","simulated","not_applicable"},"unsafe external segment")
        r.require(not s["required_real"] or s["mode"]=="sandbox","required external real segment absent")
    components=spec["components"]
    r.require(isinstance(components,list) and components,"runtime components missing")
    ids=set(); kinds=set()
    for c in components:
        k.fields(c,("id","kind","url","expected","inputs"))
        key=k.ident(c["id"])
        r.require(key not in ids and c["kind"] in KINDS,"duplicate or unknown component")
        ids.add(key);kinds.add(c["kind"])
        endpoint(c["url"])
        expected=c["expected"]
        k.fields(expected,("build","config","target","instance"))
        for v in expected.values():
            r.require(isinstance(v,str) and k.HASH.fullmatch(v),"identity must use nonsecret SHA256 tokens")
        r.require(isinstance(c["inputs"],dict) and c["inputs"],"component source/build inputs missing")
        for path,digest in c["inputs"].items():
            p=r.safe_path(root,path)
            r.require(p.is_file() and r.digest(p)==digest,"runtime build/source input drift")
        r.require(expected["build"]==canonical(c["inputs"]),"build identity not bound to reviewed input files")
        r.require(expected["config"]==spec["config_sha256"],"effective config identity mismatch")
    if plan.get("browser",{}).get("required"):
        r.require({"frontend","backend"}<=kinds,"Web identity requires frontend and backend")
        base=plan["browser"].get("base_url")
        r.require(isinstance(base,str),"reviewed browser base URL missing")
        u=urllib.parse.urlsplit(base)
        r.require(any(c["kind"]=="frontend" and urllib.parse.urlsplit(c["url"]).netloc==u.netloc for c in components),"browser target identity mismatch")
    if env.get("database_identity"):
        r.require("database" in kinds,"configured database identity missing")
    return {"contract_sha256":canonical(spec),"review_evidence_sha256":r.digest(evidence),"components":components}

def observe(bound):
    if bound is None:
        return None
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    observations={}
    for c in bound["components"]:
        nonce=uuid.uuid4().hex
        url=c["url"]+"?challenge="+nonce
        with opener.open(urllib.request.Request(url,headers={"Accept":"application/json","Cache-Control":"no-cache"}),timeout=5) as response:
            r.require(response.status==200 and response.headers.get_content_type()=="application/json","identity response invalid")
            raw=response.read(16385)
            r.require(len(raw)<=16384,"identity response oversized")
        data=json.loads(raw)
        k.fields(data,("challenge","build","config","target","instance"))
        r.require(data["challenge"]==nonce,"stale or fabricated static identity response")
        r.require({a:b for a,b in data.items() if a!="challenge"}==c["expected"],"actual runtime identity mismatch")
        observations[c["id"]]={"identity_sha256":canonical(c["expected"]),"challenge_sha256":r.sha(nonce.encode())}
    return {"status":"IDENTITY_MATCH","contract_sha256":bound["contract_sha256"],"components":observations}

def validate_observations(bound,before,after):
    seen=set()
    for item in (before,after):
        r.require(isinstance(item,dict) and item.get("status")=="IDENTITY_MATCH" and
                  item.get("contract_sha256")==bound["contract_sha256"],"runtime evidence mismatch")
        values=item["components"]
        r.require(set(values)=={c["id"] for c in bound["components"]},"missing runtime component")
        for c in bound["components"]:
            record=values[c["id"]]
            challenge=record["challenge_sha256"]
            r.require(record["identity_sha256"]==canonical(c["expected"]) and
                      isinstance(challenge,str) and k.HASH.fullmatch(challenge) and challenge not in seen,
                      "runtime observation mismatch or reused challenge")
            seen.add(challenge)


def check(root,run,plan):
    bound=contract(root,run,plan)
    return bound,observe(bound)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=("doctor",))
    p.add_argument("--root",default=".")
    p.add_argument("--run-id",required=True)
    args=p.parse_args()
    try:
        root=k.project(args.root)
        run=r.run_directory(root,args.run_id)
        bound,out=check(root,run,r.read_json(run/"plan.json"))
        r.require(bound is not None,"runtime contract missing")
        print(json.dumps(out))
        return 0
    except (OSError,ValueError,KeyError,TypeError,AttributeError,subprocess.SubprocessError) as e:
        print(json.dumps({"status":"BLOCKED","error_type":type(e).__name__}),file=sys.stderr)
        return 2

if __name__=="__main__":
    sys.exit(main())
