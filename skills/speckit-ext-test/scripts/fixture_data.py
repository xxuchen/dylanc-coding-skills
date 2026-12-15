#!/usr/bin/env python3
"""Narrow, opt-in SQLite owned-fixture row lifecycle. No arbitrary SQL or business-row deletion."""
import json
import re
import sqlite3
import subprocess
from contextlib import contextmanager

import knowledge as k
import reconcile as r

PENDING="fixture-data.pending.json"
CREATED="fixture-data.created.json"
CLEANED="fixture-data.cleanup.json"


def digest(value):
    return r.sha(json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode())


def validate(root,run,spec,configured,components):
    k.fields(spec,("database","table","owner","payload","target_sha256"))
    r.require(configured.get("allow_owned_sqlite_fixture") is True,"SQLite fixture ownership not explicitly enabled")
    r.require(isinstance(spec["table"],str) and re.fullmatch(r"speckit_fixture_[a-z0-9_]{1,40}",spec["table"])
              and spec["table"]!="speckit_fixture_identity","dedicated fixture table required")
    r.require(isinstance(spec["owner"],str) and re.fullmatch(r"speckit-[0-9a-f]{32}",spec["owner"]),"unique fixture owner token required")
    k.label(spec["payload"],2000)
    r.require(isinstance(spec["target_sha256"],str) and k.HASH.fullmatch(spec["target_sha256"]),"fixture target identity missing")
    r.require(any(c["kind"]=="database" and c["expected"]["target"]==spec["target_sha256"] for c in components),
              "fixture target not bound to reviewed runtime database")
    p=k.direct(root,spec["database"])
    r.require(p.is_file() and p.suffix.lower() in {".db",".sqlite",".sqlite3"} and p.stat().st_nlink==1,
              "existing non-linked SQLite fixture required")
    r.require(not r.git(root,"--literal-pathspecs","ls-files","-z","--",spec["database"]),"fixture database must not be tracked")
    result=subprocess.run(["git","-C",str(root),"check-ignore","--no-index","-q","--",spec["database"]],
                          stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=30)
    r.require(result.returncode==0,"fixture database must be locally ignored")
    r.require(not any(x.parent!=run for x in (root/r.RUNS).glob("*/"+PENDING)),"another run owns unresolved test data")
    return spec


def identity(path):
    st=path.stat()
    return [st.st_dev,st.st_ino]


@contextmanager
def db(root,spec,write=False,expected_identity=None):
    r.require(re.fullmatch(r"speckit_fixture_[a-z0-9_]{1,40}",spec["table"]) and spec["table"]!="speckit_fixture_identity",
              "invalid fixture table")
    path=k.direct(root,spec["database"])
    r.require(path.is_file() and path.stat().st_nlink==1,"fixture file identity invalid")
    file_id=identity(path)
    r.require(expected_identity is None or file_id==expected_identity,"database file identity changed")
    con=sqlite3.connect(path.as_uri()+("?mode=rw" if write else "?mode=ro"),uri=True,timeout=5,isolation_level=None)
    try:
        con.execute("PRAGMA trusted_schema=OFF")
        con.execute("PRAGMA foreign_keys=ON")
        con.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        r.require(identity(path)==file_id,"database replaced during open")
        marker_def=con.execute("SELECT sql FROM sqlite_master WHERE name='speckit_fixture_identity' AND type='table'").fetchone()
        r.require(marker_def is not None and " ".join(marker_def[0].split()).lower()==
                  "create table speckit_fixture_identity (target_sha256 text not null)","invalid fixture identity table")
        marker=con.execute("SELECT target_sha256 FROM speckit_fixture_identity LIMIT 2").fetchall()
        r.require(marker==[(spec["target_sha256"],)],"actual SQLite target identity mismatch")
        table=spec["table"]
        definition=con.execute("SELECT sql FROM sqlite_master WHERE name=? AND type='table'",(table,)).fetchone()
        expected="CREATE TABLE "+table+" (owner TEXT PRIMARY KEY NOT NULL, payload TEXT NOT NULL)"
        # Deliberately narrow schema: no triggers, virtual tables, generated fields,
        # custom constraints, or foreign keys. Never run project-provided SQL.
        r.require(definition is not None and " ".join(definition[0].split()).lower()==expected.lower(),
                  "unsupported fixture table schema")
        r.require(not con.execute("SELECT 1 FROM sqlite_master WHERE type='trigger' LIMIT 1").fetchone(),"database triggers require separate safe adapter")
        for (name,) in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
            if name.startswith("sqlite_"):
                continue
            quoted=name.replace('"','""')
            r.require(not con.execute('PRAGMA foreign_key_list("'+quoted+'")').fetchone(),"foreign-key schema requires separate safe adapter")
        yield con,file_id
        if write:
            con.execute("COMMIT")
        else:
            con.execute("ROLLBACK")
    finally:
        if con.in_transaction:
            con.rollback()
        con.close()


def lookup(con,spec):
    return con.execute("SELECT owner,payload FROM "+spec["table"]+" WHERE owner=?",(spec["owner"],)).fetchone()


def expected_row(spec):
    return (spec["owner"],spec["payload"])


def create(root,run,spec,contract_sha):
    for name in (PENDING,CREATED,CLEANED):
        r.require(not (run/name).exists(),"fixture lifecycle already attempted")
    with db(root,spec,True) as (con,file_id):
        r.require(lookup(con,spec) is None,"owner collision; existing row protected")
        value={"schema_version":1,"workspace":r.identity(root),"contract_sha256":contract_sha,
               "database_identity":file_id,"spec_sha256":digest(spec),"row_sha256":digest(expected_row(spec))}
        r.write_new(r.local_file(run,PENDING),value)
        con.execute("INSERT INTO "+spec["table"]+" (owner,payload) VALUES (?,?)",expected_row(spec))
        r.require(lookup(con,spec)==expected_row(spec),"fixture insert did not match")
    # Crash between commit and this record is ambiguous and remains blocked.
    r.write_new(r.local_file(run,CREATED),value)
    return {"status":"CREATED_OWNED_ROW"}


def cleanup(root,run,spec,contract_sha):
    p=r.local_file(run,PENDING)
    made=r.local_file(run,CREATED)
    done=r.local_file(run,CLEANED)
    r.require(made.is_file(),"no confirmed ownership record; manual investigation required")
    value=r.read_json(made)
    r.require(value["workspace"]==r.identity(root) and value["contract_sha256"]==contract_sha and
              value["spec_sha256"]==digest(spec) and value["row_sha256"]==digest(expected_row(spec)),
              "fixture ownership mismatch")
    if done.exists():
        result=r.read_json(done)
        r.require(result["created_sha256"]==r.digest(made) and result["status"]=="OWNED_ROW_ABSENT","invalid cleanup record")
        with db(root,spec,False,value["database_identity"]) as (con,_):
            r.require(lookup(con,spec) is None,"owned row reappeared; do not delete")
        if p.exists():
            r.require(r.read_json(p)==value,"pending journal mismatch")
            p.unlink()
        return result
    r.require(r.read_json(p)==value,"fixture journal mismatch")
    with db(root,spec,True,value["database_identity"]) as (con,_):
        row=lookup(con,spec)
        r.require(row is None or row==expected_row(spec),"owned row changed; preserve user or application data")
        if row is not None:
            cur=con.execute("DELETE FROM "+spec["table"]+" WHERE owner=? AND payload=?",expected_row(spec))
            r.require(cur.rowcount==1,"exact row cleanup failed")
        r.require(lookup(con,spec) is None,"owned row remains")
    result={"status":"OWNED_ROW_ABSENT","created_sha256":r.digest(made),"database_identity":value["database_identity"]}
    r.write_new(done,result)
    p.unlink()
    return result


def check_active(root,run,bound):
    if bound is None or "data_fixture" not in bound:
        return
    spec=bound["data_fixture"]
    value=r.read_json(r.local_file(run,CREATED))
    r.require(r.read_json(r.local_file(run,PENDING))==value and not (run/CLEANED).exists() and
              value["workspace"]==r.identity(root) and value["contract_sha256"]==bound["contract_sha256"] and
              value["spec_sha256"]==digest(spec) and value["row_sha256"]==digest(expected_row(spec)),
              "active fixture ownership not proven")
    with db(root,spec,False,value["database_identity"]) as (con,_):
        r.require(lookup(con,spec)==expected_row(spec),"fixture row absent or changed during run")


def check_completion(root,run,spec,contract_sha,hashes):
    r.require(not (run/PENDING).exists(),"unresolved owned data cleanup")
    made=r.local_file(run,CREATED)
    done=r.local_file(run,CLEANED)
    value=r.read_json(made)
    result=r.read_json(done)
    r.require(value["workspace"]==r.identity(root) and value["contract_sha256"]==contract_sha and
              value["spec_sha256"]==digest(spec) and value["row_sha256"]==digest(expected_row(spec)) and
              result["status"]=="OWNED_ROW_ABSENT" and result["created_sha256"]==r.digest(made) and
              result["database_identity"]==value["database_identity"],"fixture cleanup evidence mismatch")
    with db(root,spec,False,value["database_identity"]) as (con,_):
        r.require(lookup(con,spec) is None,"fixture residue remains")
    hashes[CREATED]=r.digest(made)
    hashes[CLEANED]=r.digest(done)
