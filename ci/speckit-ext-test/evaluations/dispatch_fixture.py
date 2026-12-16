"""Public development fixture. Loopback only. No external account, carrier or payment."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from decimal import Decimal, ROUND_HALF_UP
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
from threading import Barrier, Thread
from urllib.request import Request, urlopen

RULE = {
    "artifact": "dispatch.json",
    "distinct": [["a.ref", "b.ref"], ["po", "pro"]],
    "same": [["a.ref", "first.ref", "retry.ref"], ["b.ref", "other.ref"],
             ["po", "saved.po"], ["pro", "printed.pro"], ["first.total", "saved.total", "credit"],
             ["submitted.version", "saved.version"], ["prior.balance", "final.balance"]],
    "counts": {"input.stops": 4, "lines": 3, "debits": 1, "credits": 1,
               "notifications": 2, "denied.events": 0, "other.debits": 1, "sequence": 2},
    "ordered": [["input.stops", "manifest", "storage"], ["sequence", "notifications"],
                ["submitted.lines", "lines"]],
    "sum_half_up": [{"parts": "lines", "total": "saved.total", "places": 2}],
    "equals": {"a.state": "CANCELLED", "b.state": "BOOKED", "denied": 403,
               "applied": 1, "b.version": 2, "prior.balance": 0, "submitted.version": 1}
}
RULE["counts"]["submitted.lines"] = 3

# Failure and control labels are only for the harness. All variants share one rule.
FAULTS = {"global-key": "other.ref", "double-debit": "debits", "double-notify": "notifications",
          "sort-stops": "storage", "dedup-stop": "storage", "print-order": "manifest",
          "round-lines": "lines", "reprice": "saved.version", "overwrite": "printed.pro",
          "denial-write": "denied.events", "double-credit": "credits",
          "wrong-credit": "credit", "cancel-other": "b.state", "out-of-order": "notifications",
          "swap-fees": "submitted.lines", "stale-retry": "retry.ref"}
CLEAN = ["normal", "negative-adjustment", "half-cent", "high-precision"]
SPEC = """Approved v1 bookings lock the quoted price. v2 applies only to new bookings.
Sum signed quote lines exactly and round once to cents, ties away from zero.
Route and fee order include repeats. The manifest preserves stops and the PRO.
Requests are idempotent per customer and key. One debit on booking, one matching
credit on cancellation, two ordered notices. Only the owner can cancel.
Denied attempts leave no side effect. Repeated cancellation is idempotent."""


def initialize(path):
    with closing(sqlite3.connect(path)) as con:
        con.executescript("""
            CREATE TABLE trips(owner, token, ref, version, po, pro, total, state, PRIMARY KEY(owner,token));
            CREATE TABLE stops(owner, pos, place);
            CREATE TABLE fees(owner, pos, amount);
            CREATE TABLE ledger(owner, kind, amount);
            CREATE TABLE events(owner, kind);
            CREATE TABLE tariff(version);
            INSERT INTO tariff VALUES (1);
        """)


def api(path, fault):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            with closing(sqlite3.connect(path, timeout=8)) as con, con:
                con.execute("BEGIN IMMEDIATE")
                result = action(con, self.path, data, fault)
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps(result).encode())
    return Handler


def action(con, route, row, fault):
    sql = con.execute
    user = row["owner"]
    if route == "/book":
        key = row["token"]
        saved = sql("SELECT ref,total FROM trips WHERE token=? AND (owner=? OR ?)",
                    (key, user, fault == "global-key")).fetchone()
        if saved:
            ref, total = saved
            if fault == "double-debit":
                sql("INSERT INTO ledger VALUES (?, 'debit', ?)", (user, total))
            if fault == "double-notify":
                sql("INSERT INTO events VALUES (?, 'book')", (user,))
            return dict(ref="stale" if fault == "stale-retry" else ref, total=total, applied=0)
        cents = Decimal("0.01")
        fees = list(map(Decimal, row["lines"]))
        if fault == "round-lines":
            fees = [v.quantize(cents, rounding=ROUND_HALF_UP) for v in fees]
        total = str(sum(fees).quantize(cents, rounding=ROUND_HALF_UP))
        version = sql("SELECT version FROM tariff").fetchone()[0]
        sql("INSERT INTO trips VALUES (?,?,?,?,?,?,?,'BOOKED')",
            (user,key,row["ref"],version,row["po"],row["pro"],total))
        stops = row["stops"]
        if fault == "sort-stops":
            stops = sorted(stops)
        if fault == "dedup-stop":
            stops = list(dict.fromkeys(stops))
        con.executemany("INSERT INTO stops VALUES (?,?,?)", [(user,i,v) for i,v in enumerate(stops)])
        lines = row["lines"][::-1] if fault == "swap-fees" else row["lines"]
        con.executemany("INSERT INTO fees VALUES (?,?,?)", [(user,i,v) for i,v in enumerate(lines)])
        sql("INSERT INTO ledger VALUES (?, 'debit', ?)", (user,total))
        sql("INSERT INTO events VALUES (?, 'book')", (user,))
        return dict(ref=row["ref"], total=total, applied=1)
    if route == "/publish":
        sql("UPDATE tariff SET version=2")
        if fault == "reprice":
            sql("UPDATE trips SET version=2")
        return dict(ok=True)
    if route == "/manifest":
        po, pro = sql("SELECT po,pro FROM trips WHERE owner=?", (user,)).fetchone()
        stops = [v for v, in sql("SELECT place FROM stops WHERE owner=? ORDER BY pos", (user,))]
        return dict(pro=po if fault == "overwrite" else pro,
                    stops=stops[::-1] if fault == "print-order" else stops)
    if route == "/cancel":
        if user != row["target"]:
            if fault == "denial-write":
                sql("INSERT INTO events VALUES (?, 'leak')", (user,))
            return dict(code=403)
        state, total = sql("SELECT state,total FROM trips WHERE owner=?", (user,)).fetchone()
        if state == "BOOKED" or fault == "double-credit":
            sql("UPDATE trips SET state='CANCELLED' WHERE owner=? OR ?", (user,fault=="cancel-other"))
            sql("INSERT INTO ledger VALUES (?, 'credit', ?)",
                (user,"0.01" if fault == "wrong-credit" else total))
            if state == "BOOKED":
                sql("INSERT INTO events VALUES (?, 'cancel')", (user,))
            if fault == "out-of-order":
                sql("UPDATE events SET kind=CASE kind WHEN 'book' THEN 'cancel' ELSE 'book' END")
        return dict(code=200)
    raise ValueError("unexpected operation")


def observe(path, url, fault):
    lines = {"negative-adjustment":["99.003","-10.552","0.004"],
             "half-cent":["1","2","0.005"], "high-precision":["90071992547409.914","0.001","0.0001"]
             }.get(fault, ["41.005","22.005","-1.000"])
    request = dict(owner="A", token="submit-1", ref="A-70", po="PO5", pro="PRO9",
                   stops=["Y","X","Y","Z"], lines=lines)
    other = dict(request, owner="B", ref="B-71")

    def send(route, body):
        with urlopen(Request(url + route, data=json.dumps(body).encode()), timeout=12) as r:
            if r.status != 200:
                raise RuntimeError("transport")
            return json.load(r)

    sync = Barrier(2, timeout=10)

    def book(_):
        sync.wait()
        return send("/book", request)

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(book, range(2)))
    first, retry = sorted(responses, key=lambda x: -x["applied"])
    send("/publish", request)
    second = send("/book", other)
    printed = send("/manifest", request)
    denied = send("/cancel", dict(owner="C",target="A"))
    for _ in range(2):
        send("/cancel", dict(owner="A",target="A"))
    with closing(sqlite3.connect(path)) as db:
        def col(query):
            return [v for v, in db.execute(query)]
        def one(query):
            return next(iter(col(query)), "ABSENT")
        debits = col("SELECT amount FROM ledger WHERE owner='A' AND kind='debit'")
        credits = col("SELECT amount FROM ledger WHERE owner='A' AND kind='credit'")
        balance = sum(map(Decimal,debits))-sum(map(Decimal,credits))
        return {"a.ref":request["ref"], "b.ref":other["ref"], "first.ref":first["ref"],
            "retry.ref":retry["ref"], "other.ref":second["ref"], "first.total":first["total"],
            "applied":sum(r["applied"] for r in responses), "input.stops":request["stops"],
            "storage":col("SELECT place FROM stops WHERE owner='A' ORDER BY pos"),
            "manifest":printed["stops"], "po":request["po"], "pro":request["pro"],
            "saved.po":one("SELECT po FROM trips WHERE owner='A'"), "printed.pro":printed["pro"],
            "submitted.lines":lines, "lines":col("SELECT amount FROM fees WHERE owner='A' ORDER BY pos"),
            "saved.total":one("SELECT total FROM trips WHERE owner='A'"), "submitted.version":1,
            "saved.version":one("SELECT version FROM trips WHERE owner='A'"),
            "b.version":one("SELECT version FROM trips WHERE owner='B'"),
            "a.state":one("SELECT state FROM trips WHERE owner='A'"),
            "b.state":one("SELECT state FROM trips WHERE owner='B'"),
            "debits":debits, "credits":credits, "credit":next(iter(credits),"ABSENT"),
            "other.debits":col("SELECT amount FROM ledger WHERE owner='B' AND kind='debit'"),
            "prior.balance":0, "final.balance":int(balance*100), "denied":denied["code"],
            "denied.events":col("SELECT kind FROM events WHERE owner='C'"),
            "sequence":["book","cancel"],
            "notifications":col("SELECT kind FROM events WHERE owner='A' ORDER BY rowid")}


def exercise(fault):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder)/"dispatch.sqlite"
        initialize(path)
        with ThreadingHTTPServer(("127.0.0.1",0),api(path,fault)) as server:
            worker = Thread(target=server.serve_forever, args=(.01,), daemon=True)
            worker.start()
            try:
                return observe(path, "http://127.0.0.1:"+str(server.server_port), fault)
            finally:
                server.shutdown()
                worker.join()


if __name__ == "__main__":
    Path(sys.argv[2]).write_text(json.dumps({"case":"Dispatch::book", "values":exercise(sys.argv[1])}),
                                encoding="utf8")
