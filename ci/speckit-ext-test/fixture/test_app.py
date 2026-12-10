"""Executable acceptance cases derived from fixture/spec.md."""
import os
from pathlib import Path
import sqlite3

from playwright.sync_api import sync_playwright, expect

BASE = os.environ["FIXTURE_BASE_URL"]
DB = Path(os.environ["FIXTURE_DB"])
EVIDENCE = Path(os.environ["FIXTURE_EVIDENCE"])


def rows(item):
    with sqlite3.connect(DB) as conn:
        return conn.execute("SELECT item,quantity FROM orders WHERE item=?", (item,)).fetchall()


def test_browser_and_database():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context()
        context.tracing.start(screenshots=True, snapshots=True, sources=True)
        page = context.new_page()
        try:
            page.goto(BASE)
            page.locator("#item").fill("browser-item")
            page.locator("#quantity").fill("3")
            with page.expect_response(lambda r: r.url.endswith("/api/orders") and r.request.method == "POST") as response:
                page.get_by_role("button", name="Create").click()
            result = response.value
            assert result.status == 201
            data = result.json()
            expect(page.get_by_role("status")).to_have_text("Created: browser-item x 3", timeout=3000)
            assert data["quantity"] == 3
            assert rows("browser-item") == [("browser-item", 3)]
            readback = context.request.get(BASE + "/api/orders/" + str(data["id"]))
            assert readback.status == 200
            assert readback.json() == data
        finally:
            page.screenshot(path=str(EVIDENCE / "browser.png"))
            context.tracing.stop(path=str(EVIDENCE / "browser-trace.zip"))
            browser.close()


def test_api_and_database():
    with sync_playwright() as p:
        api = p.request.new_context()
        try:
            result = api.post(BASE + "/api/orders", data={"item": "api-item", "quantity": 7})
            assert result.status == 201
            data = result.json()
            assert data["item"] == "api-item" and data["quantity"] == 7
            assert rows("api-item") == [("api-item", 7)]
            assert api.get(BASE + "/api/orders/" + str(data["id"])).json() == data
        finally:
            api.dispose()


def test_invalid_quantity():
    with sync_playwright() as p:
        api = p.request.new_context()
        try:
            for invalid in (0, -1):
                response = api.post(BASE + "/api/orders", data={"item": "invalid-item", "quantity": invalid})
                assert response.status == 400
            assert rows("invalid-item") == []
        finally:
            api.dispose()


def test_existing_order_regression():
    with sync_playwright() as p:
        api = p.request.new_context()
        try:
            first = api.post(BASE + "/api/orders", data={"item": "old-item", "quantity": 2})
            assert first.status == 201
            original = first.json()
            assert api.post(BASE + "/api/orders", data={"item": "new-item", "quantity": 5}).status == 201
            assert api.get(BASE + "/api/orders/" + str(original["id"])).json() == original
            assert rows("old-item") == [("old-item", 2)]
        finally:
            api.dispose()
