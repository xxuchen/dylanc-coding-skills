#!/usr/bin/env python3
"""Capture Codex exec JSONL or import native host records outside the project."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

from baseline import normalize_usage, require, sha

LABEL = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9_.-]{0,150}")
LIMIT = 16 * 1024 * 1024


def label(value):
    require(type(value) is str and LABEL.fullmatch(value), "invalid identifier")
    return value


def unique(items):
    result = dict(items)
    require(len(result) == len(items), "duplicate JSON key")
    return result


def parse(raw):
    obj = json.loads(raw, object_pairs_hook=unique)
    require(isinstance(obj, dict), "object required")
    return obj


def count(value):
    require(type(value) is int and value >= 0, "invalid counter")
    return value


def counters(usage, host):
    require(isinstance(usage, dict), "missing usage")
    i, o = count(usage["input_tokens"]), count(usage["output_tokens"])
    if host == "antigravity":
        # Only for exports whose input excludes reads and has no separate writes.
        cached = count(usage["cache_read_tokens"])
        require(not any(count(usage.get(k, 0)) for k in
                        ("cache_write_tokens", "cache_creation_input_tokens")) and
                "cached_input_tokens" not in usage, "ambiguous cache convention")
        i += cached
    else:
        require("cache_read_tokens" not in usage, "mixed usage convention")
        cached = count(usage["cached_input_tokens"])
        require(cached <= i and count(usage.get("reasoning_output_tokens", 0)) <= o,
                "inconsistent token subsets")
    require(i > 0 and count(usage.get("total_tokens", i + o)) == i + o,
            "empty or inconsistent usage")
    return i, o, cached


def read_log(path, host, session=None, expected=None):
    """One fresh thread per file. No resumed history, retries or child logs spliced in."""
    thread, active, ended, bad = None, False, False, False
    children, rows, ids, spawning = set(), [], set(), set()
    total = (0, 0, 0)
    digest = hashlib.sha256()
    require(host in ("codex-exec", "codex-session", "antigravity", "chat-completions"), "unknown host")
    if host in ("antigravity", "chat-completions"):
        thread = label(session)
        require(isinstance(expected, list) and expected and len(set(expected)) == len(expected),
                "independent ordered call inventory required")
    with path.open("rb") as source:
        while raw := source.readline(LIMIT + 1):
            require(len(raw) <= LIMIT, "oversized event")
            digest.update(raw)
            msg = parse(raw)
            kind = msg.get("type")
            if host == "chat-completions":
                require(msg["object"] == "chat.completion" and "error" not in msg,
                        "only complete nonstreaming responses are supported")
                key = label(msg["id"])
                require(key not in ids, "duplicate response")
                ids.add(key)
                usage = msg["usage"]
                row = counters({"input_tokens": usage["prompt_tokens"],
                    "output_tokens": usage["completion_tokens"], "total_tokens": usage["total_tokens"],
                    "cached_input_tokens": usage.get("prompt_tokens_details", {}).get("cached_tokens", 0)}, host)
                rows.append((key, row))
                ended = True
                continue
            if host == "antigravity":
                body = msg.get("message", msg)
                require(isinstance(body, dict), "unknown message")
                if "usage" in msg and "usage" in body and msg is not body:
                    raise ValueError("ambiguous usage location")
                usage = msg.get("usage", body.get("usage"))
                if usage is None:
                    require(kind not in ("assistant", "error", "failure") and
                            body.get("role") != "assistant", "missing generation usage")
                    continue
                require(msg.get("session_id", thread) == thread, "mixed sessions")
                key = label(msg.get("call_id") or body.get("id") or msg.get("id"))
                require(key not in ids, "duplicate generation")
                ids.add(key)
                rows.append((key, counters(usage, host)))
                ended = True
                continue
            if host == "codex-session":
                payload = msg.get("payload")
                require(isinstance(payload, dict), "missing payload")
                if kind == "session_meta":
                    require(thread is None and not payload.get("forked_from_id"), "fork or duplicate")
                    thread = label(payload["id"])
                    continue
                require(thread, "session metadata missing")
                if kind == "response_item" and payload.get("name") in (
                        "spawn_agent", "spawn_agents_on_csv", "followup_task"):
                    # Rollouts don't guarantee separate non-overlapping child totals.
                    bad = True
                if kind != "event_msg":
                    require(kind in ("response_item", "turn_context", "compacted"), "unknown record")
                    continue
                event = payload["type"]
                if event == "task_started":
                    require(not active, "open task")
                    active, ended, before = True, False, total
                elif event == "token_count" and payload.get("info") is not None:
                    info = payload["info"]
                    current = counters(info["total_token_usage"], host)
                    if current == total:  # rate-limit heartbeat
                        continue
                    step = tuple(a-b for a, b in zip(current, total))
                    require(active and step == counters(info["last_token_usage"], host),
                            "missing or reset usage delta")
                    rows.append((str(len(rows)+1), step))
                    total = current
                elif event == "task_complete":
                    require(active and before != total, "unmetered task")
                    active, ended = False, True
                elif event in ("error", "turn_aborted", "stream_error") or event.startswith("collab_"):
                    bad = True
                continue
            if kind == "thread.started":
                require(thread is None, "multiple threads")
                thread = label(msg["thread_id"])
                continue
            require(thread, "thread missing")
            if kind == "turn.started":
                require(not active, "overlapping turns")
                active, ended = True, False
            elif kind == "turn.completed":
                require(active, "duplicate turn end")
                rows.append((str(len(rows)+1), counters(msg["usage"], host)))
                active, ended = False, True
            elif kind in ("item.started", "item.updated", "item.completed"):
                item = msg["item"]
                if (kind == "item.completed" and item["type"] == "error"
                        and item.get("severity") == "warning"):
                    continue  # Codex emits configuration warnings before turn.started.
                require(active and item["type"] != "error", "invalid or misplaced item")
                if item["type"] == "collab_tool_call" and item.get("tool") == "spawn_agent":
                    if kind == "item.started":
                        spawning.add(label(item["id"]))
                    if kind == "item.completed":
                        spawning.discard(item.get("id"))
                        require(item.get("sender_thread_id") == thread and
                                isinstance(item.get("receiver_thread_ids"), list)
                                and item["receiver_thread_ids"], "unresolved child")
                        children.update(label(k) for k in item["receiver_thread_ids"])
                elif item["type"] in ("sub_agent_activity", "agent_spawn"):
                    bad = True
            else:
                bad = True  # errors, failed turns, unsupported schema
    require(ended and not active and rows and not bad and not spawning, "unmetered or incomplete stream")
    if session:
        require(thread == label(session), "session mismatch")
    if expected is not None:
        require([key for key, _ in rows] == expected, "call inventory mismatch")
    return thread, children, [
        {"call_id": thread + ":" + key, "session_id": thread, "input_tokens": i,
         "output_tokens": o, "cached_input_tokens": c, "raw_ref": path.name,
         "raw_sha256": digest.hexdigest()} for key, (i, o, c) in rows]


def evidence(root, name):
    path = root / label(name)
    require(path.is_file() and not path.is_symlink() and path.resolve().parent == root,
            "missing or unsafe evidence")
    return path


def collect(root, plan):
    """List all attempts in advance, including separate reviewer and retry runs."""
    root = root.resolve(strict=True)
    attempts = plan["attempts"]
    require(isinstance(attempts, list) and attempts, "attempt inventory required")
    sessions, children, paths, events, problems = set(), set(), set(), [], []
    seen_hashes = set()
    for item in attempts:
        name = label(item["file"])
        require(name not in paths, "duplicate attempt")
        paths.add(name)
        try:
            path = evidence(root, name)
            session, extra, rows = read_log(path, item["format"], item.get("session_id"),
                                            item.get("expected_ids"))
            require(session not in sessions and session not in extra, "reused session")
            require(rows[0]["raw_sha256"] not in seen_hashes, "replayed usage stream")
            seen_hashes.add(rows[0]["raw_sha256"])
            sessions.add(session)
            children.update(extra)
            events.extend(rows)
            if "receipt" in item or (root / (path.stem + ".receipt.json")).exists():
                require(item.get("receipt") == path.stem + ".receipt.json", "capture receipt omitted")
                receipt = parse(evidence(root, item["receipt"]).read_bytes())
                require(receipt["exit_code"] == 0 and receipt["raw_sha256"] == rows[0]["raw_sha256"]
                        and receipt["task_sha256"] == (item["task_sha256"] if "task_sha256" in item else plan["task_sha256"]), "bad capture receipt")
        except (OSError, KeyError, ValueError, TypeError, RecursionError, AttributeError):
            problems.append(name)
    # A reviewer must still attest scope, absence of hidden calls and cache convention.
    if children and not plan.get("child_usage_disjoint") is True:
        problems.append("child_accounting_unverified")
    if children - sessions:
        problems.append("unmetered_child")
    if {p.name for p in root.glob("*.jsonl")} - paths:
        problems.append("unlisted_stream")
    record = {"schema_version": 1, "review_ref": plan["review_ref"],
              "expected_call_ids": [e["call_id"] for e in events],
              "complete": not problems, "events": events}
    summary = normalize_usage(record, root)
    summary.update(incomplete=problems, attempts=len(attempts), sessions=len(sessions),
                   cached_subset=sum(e["cached_input_tokens"] for e in events))
    return {"summary": summary, "usage": record}


def private(path):
    return os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb")


def save(path, obj):
    with private(path) as f:
        f.write((json.dumps(obj, ensure_ascii=True, indent=2) + "\n").encode())


def capture(args):
    project = args.project.resolve(strict=True)
    folder = args.output.resolve()
    require(project.is_dir() and not folder.is_relative_to(project), "keep logs outside project")
    prompt = args.task.read_bytes()
    require(prompt.strip() and args.timeout > 0, "task and positive timeout required")
    folder.mkdir(exist_ok=True, mode=0o700, parents=True)
    prefix = folder / label(args.name)
    raw = Path(str(prefix) + ".jsonl")
    cli = shutil.which("codex")
    require(cli, "Codex CLI unavailable")
    cmd = [cli, "exec", "--json", "--ephemeral", "--sandbox", args.sandbox,
           "--cd", str(project), "--model", label(args.model), "-"]
    with private(raw) as out, private(Path(str(prefix)+".stderr")) as err:
        try:
            code = subprocess.run(cmd, cwd=project, input=prompt, stdout=out, stderr=err,
                                  timeout=args.timeout, check=False).returncode
        except subprocess.TimeoutExpired:
            code = 124
    receipt = {"exit_code": code, "task_sha256": hashlib.sha256(prompt).hexdigest(),
               "raw_sha256": sha(raw), "model": args.model, "sandbox": args.sandbox}
    save(Path(str(prefix) + ".receipt.json"), receipt)
    return {"status": "CAPTURED_REQUIRES_REVIEW" if code == 0 else "INCOMPLETE", **receipt}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="action", required=True)
    run = sub.add_parser("capture")
    run.add_argument("--task", type=Path, required=True)
    run.add_argument("--project", type=Path, required=True)
    run.add_argument("--output", type=Path, required=True)
    run.add_argument("--model", required=True)
    run.add_argument("--name", required=True)
    run.add_argument("--timeout", type=int, default=1800)
    run.add_argument("--sandbox", choices=("read-only", "workspace-write"), default="read-only")
    read = sub.add_parser("collect")
    read.add_argument("--plan", type=Path, required=True)
    read.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    try:
        if args.action == "capture":
            result = capture(args)
        else:
            data = collect(args.plan.parent, parse(args.plan.read_bytes()))
            save(args.output, data["usage"])
            result = data["summary"]
        print(json.dumps(result, separators=(",", ":")))
        return 2 if result["status"] == "INCOMPLETE" else 0
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        print('{"status":"INCOMPLETE","tokens":null,"reason":"check inputs and evidence"}', file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
