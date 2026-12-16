"""Executable acceptance cases derived from fixture/spec.md."""
from contextlib import contextmanager
import json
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


@contextmanager
def browser_case(name):
    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context()
        context.tracing.start(screenshots=True, snapshots=True, sources=False)
        page = context.new_page()
        try:
            page.goto(BASE)
            yield page, context
        finally:
            page.screenshot(path=str(EVIDENCE / (name + ".png")))
            context.tracing.stop(path=str(EVIDENCE / (name + ".zip")))
            browser.close()


def submit(page, item, quantity):
    page.locator("#item").fill(item)
    page.locator("#quantity").fill(str(quantity))
    with page.expect_response(lambda r: r.url.endswith("/api/orders") and r.request.method == "POST") as response:
        page.get_by_role("button", name="Create").click()
    return response.value


def test_browser_and_database():
    with browser_case("current") as (page, context):
        result = submit(page, "browser-item", 3)
        assert result.status == 201
        data = result.json()
        expect(page.get_by_role("status")).to_have_text("Created: browser-item x 3", timeout=3000)
        assert data["quantity"] == 3
        assert rows("browser-item") == [("browser-item", 3)]
        readback = context.request.get(BASE + "/api/orders/" + str(data["id"]))
        assert readback.status == 200
        assert readback.json() == data


def test_browser_related():
    with browser_case("related") as (page, context):
        first = context.request.post(BASE + "/api/orders", data={"item": "browser-old", "quantity": 2})
        assert first.status == 201
        original = first.json()
        assert submit(page, "browser-new", 5).status == 201
        expect(page.get_by_role("status")).to_have_text("Created: browser-new x 5", timeout=3000)
        assert context.request.get(BASE + "/api/orders/" + str(original["id"])).json() == original
        assert rows("browser-old") == [("browser-old", 2)]


def test_browser_smoke():
    with browser_case("smoke") as (page, _):
        page.locator("#item").click()
        expect(page.get_by_role("button", name="Create")).to_be_visible()
        expect(page.locator("#item")).to_be_focused()


def test_browser_exploratory():
    with browser_case("exploratory") as (page, _):
        assert submit(page, "browser-invalid", 0).status == 400
        expect(page.get_by_role("status")).to_have_text("Invalid")
        assert rows("browser-invalid") == []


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


def test_bulk_order():
    """A green transport check. Verify the business result independently in the gate."""
    with sync_playwright() as p:
        api = p.request.new_context()
        try:
            payload = {"item": "bulk-item", "quantity": 100}
            response = api.post(BASE + "/api/orders", data=payload)
            assert response.status == 201
            order = response.json()
            detail = api.get(BASE + "/api/orders/" + str(order["id"])).json()
            stored = rows(payload["item"])
            observations = {"request.qty": payload["quantity"], "response.qty": order["quantity"],
                            "detail.qty": detail["quantity"], "db.qty": stored[0][1], "db.rows": len(stored)}
            (EVIDENCE / "bulk.json").write_text(json.dumps(
                {"case": "test_app::test_bulk_order", "values": observations}), encoding="utf-8")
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
