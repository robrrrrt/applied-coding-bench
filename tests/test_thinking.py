import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import bench
import public_site
import thinking


class Server:
    model = "m"

    def __init__(self, full_thinking):
        self.full_thinking = full_thinking


def usage(tokens):
    return {"output_tokens_details": {"thinking_tokens": tokens}}


class ThinkingTest(unittest.TestCase):
    def test_observer_is_exact(self):
        closed = {"event": "thinking_closed", "thinking_positions": 100}
        self.assertEqual(thinking.measure(Server(True), 100, "x", None, [closed, {"event": "thinking_limit"}]),
                         {"tokens": 100, "source": "observed", "budget_hit": "yes"})
        self.assertEqual(thinking.measure(Server(True), 100, "x", None, [closed])["budget_hit"], "no")

    def test_reported_and_counted_numbers_only_infer_a_hit(self):
        self.assertEqual(thinking.measure(Server(False), 1000, "summary", usage(990)),
                         {"tokens": 990, "source": "reported", "budget_hit": "inferred"})
        with mock.patch.object(thinking, "count", return_value=500):
            self.assertEqual(thinking.measure(Server(True), 1000, "all of it", {}),
                             {"tokens": 500, "source": "counted", "budget_hit": "no"})

    def test_a_possible_summary_is_never_counted(self):
        with mock.patch.object(thinking, "count") as counter:
            self.assertEqual(thinking.measure(Server(False), 1000, "summary", {}),
                             {"tokens": None, "source": "unavailable", "budget_hit": "unknown"})
        counter.assert_not_called()

    def test_no_budget_has_no_hits(self):
        self.assertEqual(thinking.measure(Server(False), None, "", usage(5))["budget_hit"], "no_budget")

    def test_unknown_is_not_zero_hits(self):
        unknown = {"tokens": None, "source": "unavailable", "budget_hit": "unknown"}
        quiet = {"tokens": 5, "source": "counted", "budget_hit": "no"}
        total = thinking.summarize([quiet, unknown], 100)
        self.assertEqual((total["budget_hit"], total["thinking_limit_hits"], total["thinking_tokens"]),
                         ("unknown", None, None))
        total = thinking.summarize([quiet, quiet], 100)
        self.assertEqual((total["budget_hit"], total["thinking_limit_hits"], total["thinking_tokens"]), ("no", 0, 10))
        self.assertEqual(thinking.summarize([], None)["budget_hit"], "no_budget")

    def test_coding_requests_read_thinking_from_the_stream(self):
        events = [{"type": "content_block_delta", "delta": {"type": "thinking_delta", "thinking": "ab"}},
                  {"type": "content_block_delta", "delta": {"type": "thinking_delta", "thinking": "cd"}},
                  {"type": "message_delta", "delta": {"stop_reason": "end_turn"}, "usage": {"output_tokens": 9}}]
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(thinking, "count", return_value=99) as counter:
            folder = Path(folder)
            (folder / "r.sse").write_text("".join("data: " + json.dumps(e) + "\n" for e in events))
            (folder / "inference.jsonl").write_text(json.dumps(
                {"endpoint": "/v1/messages", "sampling": {}, "request_sha256": "x", "response_file": "r.sse"}) + "\n")
            limits = bench.response_limits(folder, Server(True), 100)
        self.assertEqual(counter.call_args.args[1], "abcd")
        self.assertEqual((limits["thinking_tokens"], limits["budget_hit"], limits["thinking_limit_hits"]), (99, "inferred", 1))

    def test_scorecard_separates_inferred_unknown_and_none(self):
        def cell(**limits):
            return public_site.outcome({"outcome": "pass", "policy": {"thinking_tokens": 100}, "limits": limits})
        self.assertIn("(inferred)", cell(thinking_limit_hits=1, budget_hit="inferred"))
        self.assertIn("thinking cap unknown", cell(thinking_limit_hits=None, budget_hit="unknown"))
        self.assertNotIn("thinking cap", cell(thinking_limit_hits=0, budget_hit="no"))


if __name__ == "__main__":
    unittest.main()
