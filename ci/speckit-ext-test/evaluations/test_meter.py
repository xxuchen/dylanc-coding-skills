"""Conformance fixtures. None are benchmark runs."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

import meter

USAGE = dict(input_tokens=24763, cached_input_tokens=24448, output_tokens=122,
             reasoning_output_tokens=0)


def turn(thread="a", usage=USAGE):
    return [{"type": "thread.started", "thread_id": thread}, {"type": "turn.started"},
            {"type": "turn.completed", "usage": usage}]


def rollout(kind, **kw):
    return {"type": "event_msg", "payload": dict(type=kind, **kw)}


def snapshot(total=1, last=1):
    def example(n):
        return dict(input_tokens=30*n, output_tokens=7*n, total_tokens=37*n,
                    cached_input_tokens=15*n, reasoning_output_tokens=3*n)
    return rollout("token_count", info=dict(total_token_usage=example(total),
                                            last_token_usage=example(last)))


class MeterTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.plan = {"review_ref": "fixture-only", "attempts": []}

    def put(self, rows, host="codex-exec", name="a.jsonl", **kw):
        (self.root / name).write_text("".join(json.dumps(r)+"\n" for r in rows), encoding="utf8")
        self.plan["attempts"].append(dict(file=name, format=host, **kw))

    def summary(self):
        return meter.collect(self.root, self.plan)["summary"]

    def test_codex_docs_example_and_second_turn(self):
        self.put(turn()+turn()[1:])
        result = self.summary()
        self.assertEqual(result["tokens"], 49770)
        self.assertEqual(result["cached_subset"], 48896)
        self.assertFalse(result["release_authorized"])

    def test_missing_retry_is_not_free(self):
        self.put(turn())
        self.put(turn("b")[:-1]+[{"type": "turn.failed"}], name="retry.jsonl")
        self.assertIsNone(self.summary()["tokens"])
        self.assertEqual(self.summary()["recorded_subtotal"], 24885)
        self.plan["attempts"].pop()
        self.assertIn("unlisted_stream", self.summary()["incomplete"])

    def test_independent_child_must_be_present(self):
        events = turn()
        events.insert(2, {"type":"item.completed", "item":{"type":"collab_tool_call",
                         "tool":"spawn_agent", "sender_thread_id":"a", "receiver_thread_ids":["b"]}})
        self.put(events)
        self.assertIsNone(self.summary()["tokens"])
        self.put(turn("b"), name="review.jsonl")
        self.assertIsNone(self.summary()["tokens"])
        self.plan["child_usage_disjoint"] = True
        self.assertEqual(self.summary()["tokens"], 49770)

    def test_duplicate_session(self):
        self.put(turn())
        self.put(turn(), name="again.jsonl")
        self.assertIsNone(self.summary()["tokens"])

    def test_unusable_streams(self):
        for events in ([], turn()[:-1], turn()+turn(), turn()+turn()[-1:],
                       turn(usage=dict(USAGE, cached_input_tokens=25000)),
                       turn(usage=dict(USAGE, output_tokens=False)),
                       turn(usage=dict(USAGE, reasoning_output_tokens=124)),
                       turn(usage=dict(USAGE, total_tokens=3)), turn(usage={}),
                       turn()+[{"type":"error"}]):
            with self.subTest(events=events):
                self.plan["attempts"].clear()
                self.put(events)
                self.assertIsNone(self.summary()["tokens"])

    def test_cumulative_snapshots_and_heartbeat(self):
        self.put([{"type":"session_meta","payload":{"id":"thread"}},
                  rollout("task_started"), snapshot(), snapshot(), snapshot(2),
                  rollout("task_complete")], "codex-session")
        self.assertEqual(self.summary()["tokens"], 74)
        self.assertEqual(self.summary()["observed_calls"], 2)

    def test_incomplete_snapshot_deltas(self):
        for events in ([snapshot(2)], [snapshot(), snapshot(3)], [snapshot(), snapshot(2), snapshot()]):
            self.plan["attempts"].clear()
            self.put([{"type":"session_meta","payload":{"id":"thread"}},
                      rollout("task_started"), *events, rollout("task_complete")], "codex-session")
            self.assertIsNone(self.summary()["tokens"])

    def test_anti_disjoint_input_only_and_call_inventory(self):
        sample = {"id":"msg1", "type":"assistant",
                  "usage":{"input_tokens":25,"cache_read_tokens":100,"output_tokens":7}}
        self.put([sample], "antigravity", session_id="thread", expected_ids=["msg1"])
        self.assertEqual(self.summary()["tokens"],132)
        self.plan["attempts"][0]["expected_ids"].append("msg2")
        self.assertIsNone(self.summary()["tokens"])
        self.plan["attempts"].clear()
        sample["usage"]["cached_input_tokens"] = 25
        self.put([sample], "antigravity", session_id="thread", expected_ids=["msg1"])
        self.assertIsNone(self.summary()["tokens"])

    def test_receipt_mismatch_or_failed_process(self):
        self.put(turn(), receipt="a.receipt.json")
        self.plan["task_sha256"] = "a"*64
        digest = hashlib.sha256((self.root/"a.jsonl").read_bytes()).hexdigest()
        for status, key, value in [(0,digest,24885), (0,"wrong",None), (1,digest,None)]:
            (self.root/"a.receipt.json").write_text(json.dumps(dict(exit_code=status,
                raw_sha256=key,task_sha256="a"*64)), encoding="utf8")
            self.assertEqual(self.summary()["tokens"], value)

    def test_does_not_copy_contents_or_accept_duplicate_keys(self):
        events = turn()
        events.insert(2, {"type":"item.completed","item":{"type":"agent_message","text":"PRIVATE"}})
        self.put(events)
        self.assertNotIn("PRIVATE", str(meter.collect(self.root,self.plan)))
        with self.assertRaises(ValueError):
            meter.parse('{"a": 1, "a": 2}')
        with self.assertRaises(ValueError):
            meter.label("../other")

    def test_completion_id_and_total(self):
        response = dict(id="responseA",object="chat.completion",
                        usage=dict(prompt_tokens=81, completion_tokens=9, total_tokens=90))
        self.put([response],"chat-completions",session_id="cloud",expected_ids=["responseA"])
        self.assertEqual(self.summary()["tokens"],90)
        self.plan["attempts"].clear()
        response["usage"]["total_tokens"] = 91
        self.put([response],"chat-completions",session_id="cloud",expected_ids=["responseA"])
        self.assertIsNone(self.summary()["tokens"])

    def test_startup_warning_is_not_a_turn_or_a_failure(self):
        events = turn()
        events.insert(1, {"type":"item.completed","item":{"id":"item_0","type":"error",
                          "severity":"warning","message":"model metadata unavailable"}})
        self.put(events)
        self.assertEqual(self.summary()["tokens"],24885)
        self.plan["attempts"].clear()
        del events[1]["item"]["severity"]
        self.put(events)
        self.assertIsNone(self.summary()["tokens"])

    def test_unfinished_child_does_not_disappear(self):
        events = turn()
        events.insert(2, {"type":"item.started","item":{"type":"collab_tool_call",
                         "tool":"spawn_agent","id":"c1"}})
        self.put(events)
        self.assertIsNone(self.summary()["tokens"])

    def test_response_stream_accounting(self):
        import local_usage
        usage = {"input_tokens":20,"output_tokens":3,"input_tokens_details":{"cached_tokens":8},
                 "total_tokens":23}
        event = {"response":{"usage":usage}}
        observed = dict(local_usage.observation(event),status="recorded")
        self.assertEqual(local_usage.stats([observed])["tokens"],23)
        self.assertIsNone(local_usage.stats([])["tokens"])
        partial = local_usage.stats([observed,{"status":"unmetered"}])
        self.assertEqual(partial["subtotal"],23)
        self.assertIsNone(partial["tokens"])
        usage["total_tokens"] += 8
        with self.assertRaises(ValueError):
            local_usage.observation(event)

    def test_incomplete_response_still_costs_tokens(self):
        import local_usage
        usage = dict(input_tokens=5020,output_tokens=768,total_tokens=5788)
        last = dict(type="response.incomplete",response={"usage":usage})
        summary = local_usage.stats([local_usage.terminal(last)])
        self.assertEqual(summary["tokens"],5788)
        self.assertEqual(summary["completed"],0)
        self.assertEqual(local_usage.terminal(dict(type="response.created")), {})
