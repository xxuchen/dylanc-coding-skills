"""Observe usage on the ephemeral test model only. Never forward headers or store prompts."""
from contextlib import contextmanager
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from threading import Thread

from meter import count, require


def terminal(event):
    kind = event.get("type")
    if kind in {"response.completed","response.incomplete","response.failed"}:
        return dict(observation(event),status="recorded",terminal=kind)
    return {}


def observation(event):
    response = event["response"]
    usage = response["usage"]
    i, o = count(usage["input_tokens"]), count(usage["output_tokens"])
    cached = count(usage.get("input_tokens_details", {}).get("cached_tokens",0))
    require(i > 0 and cached <= i and i + o == count(usage["total_tokens"]), "invalid usage")
    return {"input":i, "output":o, "cached":cached, "total":i+o}


@contextmanager
def measure():
    rows = []

    class LocalOnly(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            if self.path != "/v1/responses":
                self.send_error(404)
                return
            row = {"status":"unmetered"}
            rows.append(row)
            length = int(self.headers.get("Content-Length",-1))
            if not 0 < length <= 4*1024*1024:
                self.send_error(413)
                return
            source = HTTPConnection("127.0.0.1",18431,timeout=180)
            try:
                source.request("POST", "/v1/responses", body=self.rfile.read(length),
                               headers={"Content-Type":"application/json","Accept":"text/event-stream"})
                upstream = source.getresponse()
                row["http"] = upstream.status
                self.send_response(upstream.status)
                self.send_header("Content-Type",upstream.getheader("Content-Type","text/event-stream"))
                self.send_header("Connection","close")
                self.end_headers()
                for line in upstream:
                    if line.startswith(b"data:"):
                        try:
                            event = json.loads(line[5:])
                            row.update(terminal(event))
                        except (AttributeError,KeyError,TypeError,ValueError):
                            pass
                    self.wfile.write(line)
                    self.wfile.flush()
            except (BrokenPipeError,ConnectionResetError):
                row["disconnect"] = True
            finally:
                source.close()

    with ThreadingHTTPServer(("127.0.0.1",0),LocalOnly) as server:
        worker=Thread(target=server.serve_forever,args=(.05,),daemon=True)
        worker.start()
        try:
            yield "http://127.0.0.1:"+str(server.server_port), rows
        finally:
            server.shutdown()
            worker.join()


def stats(rows):
    # Include errored launches. An absent raw count is never a zero-cost call.
    known = [r["total"] for r in rows if r["status"] == "recorded"]
    return {"requests":len(rows), "observed":len(known), "subtotal":sum(known),
            "completed":sum(r.get("terminal")=="response.completed" for r in rows),
            "tokens":sum(known) if rows and len(known)==len(rows) else None}
