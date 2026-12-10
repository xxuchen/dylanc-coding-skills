"""Read-only live probe of the synthetic isolated environment."""
import os
from pathlib import Path
import sqlite3
import urllib.request
import json
from playwright.sync_api import sync_playwright

base = os.environ["FIXTURE_BASE_URL"]
with urllib.request.urlopen(base + "/health", timeout=5) as response:
    assert json.load(response) == {"status": "ok"}
db = Path(os.environ["FIXTURE_DB"]).resolve()
with sqlite3.connect(db.as_uri() + "?mode=ro", uri=True) as conn:
    assert conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0] >= 0
with sync_playwright() as p:
    browser = p.chromium.launch()
    try:
        page = browser.new_page()
        assert page.goto(base).status == 200
        assert page.get_by_role("button", name="Create").count() == 1
    finally:
        browser.close()
