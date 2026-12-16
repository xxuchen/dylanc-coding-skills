#!/usr/bin/env python3
"""Small advisory feature index. No approvals, test execution or persistent trust state."""
import argparse
import json
import re
import subprocess
import sys

import knowledge as k
import reconcile as r

INDEX = ".specify/verification/feature-index.json"


def source_hash(root, name):
    # Only project-local regular, non-sensitive files. No raw content in output.
    return r.digest(k.direct(root, name))


def load(root):
    path = root / INDEX
    k.require(path.resolve() == path, "redirected feature index")
    if not path.exists():
        return {}
    data = r.read_json(path, k.MAX_BYTES)
    k.fields(data, ("version", "features"))
    k.require(type(data["version"]) is int and data["version"] == 1, "unsupported feature index")
    rows = k.index(data["features"])
    for row in rows.values():
        k.fields(row, ("id", "name", "sources", "tests", "depends_on"), ("notes", "unknowns"))
        k.label(row["name"])
        sources = row["sources"]
        k.require(isinstance(sources, dict) and bool(sources), "feature needs actual source paths")
        for name, sha in sources.items():
            k.path_name(name)
            k.require(isinstance(sha, str) and k.HASH.fullmatch(sha), "invalid source fingerprint")
        for key in ("tests", "depends_on", "unknowns"):
            values = row.get(key, [])
            k.require(isinstance(values, list) and all(isinstance(v, str) for v in values)
                      and len(values) == len(set(values)), "invalid feature list: " + key)
        k.require(set(row["tests"]) <= set(sources), "test paths must have fingerprints")
        k.require(set(row["depends_on"]) <= set(rows) - {row["id"]}, "unknown/self dependency")
        if "notes" in row:
            k.label(row["notes"], 1000)
        for value in row.get("unknowns", []):
            k.label(value, 300)
    return rows


def closure(rows, seeds, reverse=False):
    """A depends on B: changing B can affect A, not every sibling or prerequisite."""
    neighbors = {i: set(row["depends_on"]) for i, row in rows.items()}
    if reverse:
        inverse = {i: set() for i in rows}
        for i, deps in neighbors.items():
            for dep in deps:
                inverse[dep].add(i)
        neighbors = inverse
    seen = set(seeds)
    pending = list(seeds)
    while pending:
        new = neighbors[pending.pop()] - seen
        seen.update(new)
        pending.extend(new)
    return seen



def dependency_cycles(rows):
    """Return deterministic cyclic dependency groups without recursion limits."""
    graph = {key: set(row["depends_on"]) for key, row in rows.items()}
    state = {}
    cycles = set()

    for start in sorted(graph):
        if state.get(start, 0) != 0:
            continue
        path = [start]
        positions = {start: 0}
        state[start] = 1
        pending = [(start, iter(sorted(graph[start])))]
        while pending:
            node, neighbors = pending[-1]
            try:
                neighbor = next(neighbors)
            except StopIteration:
                pending.pop()
                path.pop()
                positions.pop(node, None)
                state[node] = 2
                continue
            status = state.get(neighbor, 0)
            if status == 0:
                state[neighbor] = 1
                positions[neighbor] = len(path)
                path.append(neighbor)
                pending.append((neighbor, iter(sorted(graph[neighbor]))))
            elif status == 1:
                cycles.add(tuple(sorted(path[positions[neighbor]:])))
    return [list(group) for group in sorted(cycles)]

def query(root, target, base=None, *, delta=None):
    rows = load(root)
    selected = set(rows) if target == "all" else {
        i for i, row in rows.items() if target in (i, row["name"])}
    if delta is None:
        delta = r.git_changes(root, base)
    changed = set(delta["changes"]) - {INDEX}
    mapped = set().union(*(set(row["sources"]) for row in rows.values()))
    direct = {i for i, row in rows.items() if changed & set(row["sources"])}
    affected = closure(rows, direct, reverse=True)
    context = closure(rows, selected | affected)
    cycles = [cycle for cycle in dependency_cycles(rows) if set(cycle) & context]
    hashes = {}
    result = []
    stale = set()
    for i in sorted(context):
        row = rows[i]
        mismatches = []
        for name, expected in row["sources"].items():
            if name not in hashes:
                try:
                    hashes[name] = source_hash(root, name)
                except (OSError, ValueError):
                    hashes[name] = None
            if hashes[name] != expected:
                mismatches.append(name)
        if mismatches:
            stale.add(i)
        result.append({"id": i, "name": row["name"], "sources": list(row["sources"]),
                       "tests": row["tests"], "depends_on": row["depends_on"],
                       "notes": row.get("notes", ""), "unknowns": row.get("unknowns", []),
                       "changed_sources": sorted(mismatches)})
    # A stale prerequisite is also a regression lead for its known consumers.
    affected |= closure(rows, stale, reverse=True)
    # Newly discovered consumers are candidates only; their paths have not been read.
    suspect = closure(rows, stale, reverse=True) | affected
    for item in result:
        item["state"] = "REVIEW_CHANGED" if item["id"] in suspect else "SOURCE_MATCH"
    unresolved = list(delta["unknown"])
    if not selected:
        unresolved.append("target missing or index empty; inspect actual Spec and source")
    if target != "all" and len(selected) > 1:
        unresolved.append("ambiguous target; resolve before acceptance")
    if changed - mapped:
        unresolved.append("unmapped changes need actual classification")
    if any(r.CONTRACT.search(path) for path in changed):
        unresolved.append("shared contract/config/security/schema changes need broader review")
    if cycles:
        unresolved.append("cyclic feature dependencies require actual boundary review")
    if any(item["unknowns"] for item in result):
        unresolved.append("recorded unknown dependency or operation")
    return {"status": "REVIEW_REQUIRED", "coverage": "UNKNOWN",
            "base": delta["base"], "selected": sorted(selected),
            "direct_changes": sorted(direct), "regression_candidates": sorted(selected | affected),
            "context_only": sorted(context - selected - affected),
            "uninspected_candidates": sorted(affected - context),
            "dependency_cycles": cycles, "unmapped_paths": sorted(changed - mapped), "review_reasons": unresolved,
            "records": result,
            "note": "Advisory only. SOURCE_MATCH is a reusable reading lead, not approval, complete scope or PASS. Inspect actual Spec, new paths, dependencies and risks; broaden or block unresolved material impact. Always execute current tests."}


_UNSAFE_DETAIL = re.compile(r"(?:https?://\S+|[A-Za-z]:\\[^\s'\"]+|[A-Za-z0-9_\-]{24,})")


def _safe_detail(exc):
    if isinstance(exc, json.JSONDecodeError):
        return "invalid JSON"
    if not isinstance(exc, ValueError):
        return ""
    text = " ".join(str(exc).split())
    text = _UNSAFE_DETAIL.sub("[redacted]", text)
    return text[:160]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("query", "fingerprints"))
    p.add_argument("--root", default=".")
    p.add_argument("--target")
    p.add_argument("--base")
    p.add_argument("--path", action="append")
    p.add_argument("--limit", type=int, default=20)
    p.add_argument("--offset", type=int, default=0)
    args = p.parse_args()
    try:
        root = k.project(args.root)
        if args.action == "fingerprints":
            k.require(bool(args.path), "supply actual paths")
            value = {name: source_hash(root, name) for name in args.path}
        else:
            k.require(bool(args.target), "supply exact target or all")
            value = query(root, args.target, args.base)
            for key in ("records", "unmapped_paths", "dependency_cycles"):
                value[key] = k.page(value[key], args.limit, args.offset)
        print(json.dumps(value, ensure_ascii=True, indent=2))
        return 0
    except (OSError, ValueError, TypeError, KeyError, AttributeError, subprocess.SubprocessError) as exc:
        payload = {"status": "INDEX_UNAVAILABLE", "error_type": type(exc).__name__,
                   "note": "Inspect actual Spec, Git and source without relying on this index."}
        detail = _safe_detail(exc)
        if detail:
            payload["detail"] = detail
        print(json.dumps(payload, ensure_ascii=True), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
