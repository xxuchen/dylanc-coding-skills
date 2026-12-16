"""Real local HTTP/SQLite fixture, intentionally injectable defects."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sqlite3

HTML = """<!doctype html><html><body>
<form id="order"><label>Item <input id="item"></label>
<label>Quantity <input id="quantity" type="number"></label><button>Create</button></form>
<div id="result" role="status"></div>
<script>
document.querySelector('#order').addEventListener('submit', async e => {
  e.preventDefault();
  const r = await fetch('/api/orders', {method:'POST',
    headers:{'Content-Type':'application/json'},
    body:JSON.stringify({item:document.querySelector('#item').value,
                         quantity:Number(document.querySelector('#quantity').value)})});
  const data = await r.json();
  document.querySelector('#result').textContent = r.ok ?
    'Created: ' + data.item + ' x ' + (data.quantity + __UI_DELTA__) : 'Invalid';
});
</script></body></html>"""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", required=True)
    parser.add_argument("--port-file", required=True)
    parser.add_argument("--fault", choices=("none", "ui", "data", "clamp"), default="none")
    args = parser.parse_args()
    db = Path(args.db)
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE orders (id INTEGER PRIMARY KEY, item TEXT NOT NULL, quantity INTEGER NOT NULL)")

    class Handler(BaseHTTPRequestHandler):
        def reply(self, status, data, content_type="application/json"):
            body = (json.dumps(data) if content_type == "application/json" else data).encode()
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/health":
                self.reply(200, {"status": "ok"})
            elif self.path == "/":
                self.reply(200, HTML.replace("__UI_DELTA__", "1" if args.fault == "ui" else "0"), "text/html")
            elif self.path.startswith("/api/orders/"):
                try:
                    order_id = int(self.path.rsplit("/", 1)[1])
                except ValueError:
                    self.reply(404, {})
                    return
                with sqlite3.connect(db) as conn:
                    row = conn.execute("SELECT id,item,quantity FROM orders WHERE id=?", (order_id,)).fetchone()
                self.reply(200, dict(zip(("id", "item", "quantity"), row))) if row else self.reply(404, {})
            else:
                self.reply(404, {})

        def do_POST(self):
            if self.path != "/api/orders":
                self.reply(404, {})
                return
            try:
                data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                item, quantity = data["item"], data["quantity"]
                if not isinstance(item, str) or not item.strip() or type(quantity) is not int or quantity <= 0:
                    raise ValueError("invalid order")
            except (ValueError, TypeError, KeyError):
                self.reply(400, {"error": "invalid order"})
                return
            with sqlite3.connect(db) as conn:
                stored = min(quantity, 99) if args.fault == "clamp" else quantity
                cur = conn.execute("INSERT INTO orders(item,quantity) VALUES (?,?)",
                                   (item, stored + (1 if args.fault == "data" else 0)))
                order_id = cur.lastrowid
            self.reply(201, {"id": order_id, "item": item, "quantity": quantity})

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        Path(args.port_file).write_text(str(server.server_port), encoding="ascii")
        server.serve_forever()


if __name__ == "__main__":
    main()
