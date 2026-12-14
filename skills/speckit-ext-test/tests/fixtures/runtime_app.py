"""Disposable actual loopback application with SQLite-backed target identity."""
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlsplit, parse_qs


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(value):
    return sha(json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode())


root=Path.cwd()
port=int(sys.argv[1])
instance=sys.argv[2]
db=root/"fixture.db"
# Open only the pre-created disposable fixture database. No data writes.
connection=sqlite3.connect(db.resolve().as_uri()+"?mode=ro",uri=True)
build=canonical({"app.py":sha(Path(__file__).read_bytes())})
config=sha((root/".specify/verification/config.json").read_bytes())


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        path=urlsplit(self.path)
        if path.path=="/":
            raw=b"""<!doctype html><html><head><link rel="icon" href="data:,"></head><body><button id="quote">Quote</button><output id="amount"></output><script>document.querySelector('#quote').onclick=async()=>{const r=await fetch('/quote');document.querySelector('#amount').textContent=(await r.json()).amount;};</script></body></html>"""
            self.send_response(200)
            self.send_header("Content-Type","text/html")
            self.send_header("Content-Length",str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return
        if path.path=="/identity":
            value=connection.execute("select target from identity").fetchone()[0]
            payload={"challenge":parse_qs(path.query).get("challenge",[""])[0],
                     "build":build,"config":config,"target":sha(value.encode()),
                     "instance":instance,"pid":os.getpid()}
        elif path.path=="/quote":
            value=connection.execute("select amount from quote").fetchone()[0]
            payload={"amount":value}
        else:
            self.send_error(404)
            return
        raw=json.dumps(payload).encode()
        self.send_response(200)
        self.send_header("Content-Type","application/json")
        self.send_header("Content-Length",str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


HTTPServer(("127.0.0.1",port),Handler).serve_forever()
