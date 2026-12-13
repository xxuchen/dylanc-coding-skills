"""Browser plan and Playwright trace checks; no browser dependency in the gate."""
import json
from pathlib import Path
from urllib.parse import urlsplit
import zipfile

CATEGORIES = {"current", "related", "smoke", "exploratory"}
INTERACTIONS = {"click", "dblclick", "fill", "type", "press", "selectoption", "check",
                "uncheck", "setinputfiles", "tap", "hover", "draganddrop", "presssequentially"}
WEB_EXTENSIONS = {".vue", ".tsx", ".jsx", ".svelte", ".html", ".htm", ".razor", ".cshtml"}
WEB_DEPENDENCIES = {"vue", "react", "react-dom", "next", "nuxt", "svelte", "@angular/core",
                    "vite", "@sveltejs/kit", "@playwright/test", "playwright"}
IGNORED_PARTS = {"node_modules", "vendor", "target", "dist", "build", ".agents",
                 ".specify", ".git", "docs", "documentation", "tests", "test", "fixtures", "ci"}


def text(value):
    return isinstance(value, str) and bool(value.strip())


def endpoint(value):
    if not text(value):
        raise ValueError("missing HTTP endpoint")
    u = urlsplit(value)
    if u.scheme not in ("http", "https") or not u.hostname or u.username or u.password:
        raise ValueError("expected HTTP(S) URL without credentials")
    return (u.scheme, u.hostname.lower(), u.port or (443 if u.scheme == "https" else 80), u.path or "/")


def configured_frontend(root):
    config = root / ".specify/verification/config.json"
    if config.is_file():
        env = json.loads(config.read_text(encoding="utf-8")).get("environment", {})
        return env.get("frontend_url") or None
    return None


def detected_web(root, names):
    """Conservative hints, not a complete application classifier."""
    if configured_frontend(root):
        return True
    for name in names:
        rel = Path(name)
        if any(part.lower() in IGNORED_PARTS for part in rel.parts[:-1]):
            continue
        path = root / rel
        if not path.is_file():
            continue
        if rel.suffix.lower() in WEB_EXTENSIONS:
            return True
        if rel.name == "package.json" and path.stat().st_size <= 2 * 1024 * 1024:
            try:
                pkg = json.loads(path.read_text(encoding="utf-8"))
                deps = set()
                for key in ("dependencies", "devDependencies", "peerDependencies"):
                    deps.update(pkg.get(key, {}))
                if deps & WEB_DEPENDENCIES:
                    return True
            except (ValueError, TypeError, AttributeError):
                continue
    return False


def validate(plan, jobs, web, frontend=None):
    browser = plan.get("browser")
    if not isinstance(browser, dict) or type(browser.get("required")) is not bool:
        raise ValueError("explicit browser applicability required in every plan")
    if not browser["required"]:
        if web:
            raise ValueError("Web project requires browser verification")
        if not text(browser.get("reason")):
            raise ValueError("non-Web plan requires reviewed browser exclusion reason")
        return []
    base = endpoint(browser.get("base_url"))
    if frontend and endpoint(frontend)[:3] != base[:3]:
        raise ValueError("browser origin must match project frontend_url")
    entries = browser.get("cases")
    if not isinstance(entries, list) or not entries:
        raise ValueError("browser cases required")
    ids, files, refs, categories = set(), set(), set(), set()
    covered = {"scenarios": set(), "regressions": set()}
    for item in entries:
        if not isinstance(item, dict):
            raise ValueError("invalid browser case")
        key = item.get("id")
        if not text(key) or key in ids:
            raise ValueError("duplicate or missing browser case id")
        ids.add(key)
        cat = item.get("category")
        if cat not in CATEGORIES:
            raise ValueError("invalid browser category: " + key)
        categories.add(cat)
        for field in ("title", "steps", "expected"):
            if not text(item.get(field)):
                raise ValueError("missing business " + field + ": " + key)
        job, case = item.get("job"), item.get("case")
        if job not in jobs or not jobs[job].get("junit") or not text(case) or (job, case) in refs:
            raise ValueError("each browser case needs a distinct native JUnit testcase: " + key)
        refs.add((job, case))
        for field, suffix in (("trace", ".zip"), ("screenshot", ".png")):
            name = item.get(field)
            if not text(name) or Path(name).suffix.lower() != suffix or name in files or name not in jobs[job].get("artifacts", []):
                raise ValueError("unique captured browser " + field + " required: " + key)
            files.add(name)
        url = endpoint(item.get("page_url"))
        if url[:3] != base[:3]:
            raise ValueError("browser page must match configured frontend origin: " + key)
        requests = item.get("api_requests")
        if not isinstance(requests, list):
            raise ValueError("explicit API request applicability required: " + key)
        if not requests and not text(item.get("no_api_reason")):
            raise ValueError("missing reason for no browser API assertion: " + key)
        for req in requests:
            endpoint(req["url"])
            if req.get("method") not in ("GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS") or type(req.get("status")) is not int or not 100 <= req["status"] <= 599:
                raise ValueError("invalid planned browser API request: " + key)
        for group in covered:
            mapped = item.get(group, [])
            if not isinstance(mapped, list):
                raise ValueError("invalid browser scope mapping")
            for mid in mapped:
                if mid not in plan[group] or {"job": job, "case": case} not in plan[group][mid]:
                    raise ValueError("browser case must map to the same native testcase in " + group + ": " + str(mid))
                covered[group].add(mid)
        if cat == "current" and not item.get("scenarios"):
            raise ValueError("current browser case needs scenario mapping")
        if cat == "related" and not item.get("regressions"):
            raise ValueError("related browser case needs regression mapping")
    if not {"current", "smoke", "exploratory"}.issubset(categories):
        raise ValueError("browser current, smoke and exploratory cases are mandatory")
    exclusions = browser.get("non_browser", {})
    if not isinstance(exclusions, dict):
        raise ValueError("invalid non-browser scope")
    for group in covered:
        omitted = exclusions.get(group, {})
        if not isinstance(omitted, dict) or any(k not in plan[group] or not text(v) for k, v in omitted.items()):
            raise ValueError("invalid non-browser rationale: " + group)
        if set(omitted) & covered[group] or set(plan[group]) != set(omitted) | covered[group]:
            raise ValueError("unclassified browser scope: " + group)
    if covered["regressions"] and "related" not in categories:
        raise ValueError("related browser regression case required")
    if not covered["regressions"] and not text(browser.get("no_related_reason")):
        raise ValueError("no related browser regression requires explicit reviewed rationale")
    return entries


def trace_records(archive, suffix):
    names = [x for x in archive.infolist() if x.filename.endswith(suffix)]
    if not names:
        raise ValueError("missing Playwright " + suffix + " evidence")
    if sum(x.file_size for x in names) > 64 * 1024 * 1024:
        raise ValueError("trace records exceed 64 MiB; split cases")
    for member in names:
        with archive.open(member) as stream:
            for line in stream:
                if len(line) > 4 * 1024 * 1024:
                    raise ValueError("oversized trace record")
                if line.strip():
                    yield json.loads(line)


def inspect_trace(path, item):
    """Check actual native trace structure, navigation, action, assertion, HTTP evidence."""
    with zipfile.ZipFile(path) as archive:
        if len(archive.infolist()) > 50000:
            raise ValueError("trace archive too many entries")
        records = list(trace_records(archive, ".trace"))
        before = {r.get("callId"): r for r in records if r.get("type") == "before" and r.get("callId")}
        after = {r.get("callId"): r for r in records if r.get("type") == "after" and r.get("callId")}
        successful = [r for k, r in before.items() if k in after and not after[k].get("error")]
        if not any(r.get("type") == "context-options" and r.get("browserName") in ("chromium", "firefox", "webkit") for r in records):
            raise ValueError("real browser context missing")
        page = endpoint(item["page_url"])
        def matches_nav(r):
            if r.get("method") != "goto":
                return False
            try:
                return endpoint(r.get("params", {}).get("url")) == page
            except (ValueError, TypeError):
                return False
        if not any(matches_nav(r) for r in successful):
            raise ValueError("successful navigation to expected application page missing")
        if not any(str(r.get("method", "")).lower() in INTERACTIONS for r in successful):
            raise ValueError("successful browser interaction missing")
        if not any(str(r.get("method", "")).lower() == "expect" or
                   str(r.get("apiName", "")).lower().startswith("expect.") for r in successful):
            raise ValueError("native browser assertion missing")
        network = []
        for r in trace_records(archive, ".network"):
            if r.get("type") != "resource-snapshot":
                continue
            snap = r.get("snapshot", {})
            req, response = snap.get("request", {}), snap.get("response", {})
            try:
                network.append((req.get("method"), endpoint(req.get("url")), response.get("status")))
            except (ValueError, TypeError):
                continue
        if not any(method == "GET" and url == page and type(status) is int and 200 <= status < 400
                   for method, url, status in network):
            raise ValueError("application page HTTP response missing")
        for req in item["api_requests"]:
            if (req["method"], endpoint(req["url"]), req["status"]) not in network:
                raise ValueError("planned browser API response missing")
    return True


def evaluate(run, entries, statuses, cases, safe):
    rows, blocked = [], []
    for item in entries:
        row = {k: item[k] for k in ("id", "category", "title", "steps", "expected", "job", "case", "trace", "screenshot")}
        row["status"] = "BLOCKED"
        row["actual"] = "本次浏览器执行证据未通过检查"
        try:
            native = cases.get(item["job"], {}).get(item["case"])
            if native == "FAIL":
                row["status"] = "FAIL"
                row["actual"] = "本用例实际失败；查看原生报告及 Trace"
                rows.append(row)
                continue
            if native != "PASS" or statuses.get(item["job"]) not in ("PASS", "FAIL"):
                raise ValueError("no passing captured native testcase")
            screenshot = safe(run, item["screenshot"])
            with screenshot.open("rb") as stream:
                if stream.read(8) != b"\x89PNG\r\n\x1a\n" or screenshot.stat().st_size <= 8:
                    raise ValueError("invalid screenshot")
            inspect_trace(safe(run, item["trace"]), item)
            row["status"] = "PASS"
            row["actual"] = "原生测试通过；本次浏览器导航、交互、断言和网络证据已核对"
        except (OSError, ValueError, KeyError, TypeError, AttributeError, zipfile.BadZipFile) as exc:
            row["actual"] = str(exc)
            blocked.append("browser " + item["id"] + ": " + str(exc))
        rows.append(row)
    return rows, blocked
