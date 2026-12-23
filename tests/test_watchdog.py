import json
from pathlib import Path
import sys
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import watchdog as wd


def sse(events):
    return b"".join(b"data: " + json.dumps(e).encode() + b"\n\n" for e in events)


def text(s):
    return {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": s}}


class Periodic(unittest.TestCase):
    def test_finds_a_repeating_tail(self):
        unit = "I should check the function again. Let me re-read the code carefully. "
        self.assertEqual(wd.periodic_tail("intro " * 50 + unit * 400), len(unit))

    def test_ignores_ordinary_code_and_prose(self):
        lines = "\n".join(f"def f{i}(x):\n    return x * {i} + {i * i % 17}  # case {i}" for i in range(600))
        self.assertIsNone(wd.periodic_tail(lines))
        self.assertIsNone(wd.periodic_tail("short " * 100))

    def test_long_periods_are_not_loops(self):
        import random
        rng = random.Random(7)
        block = "".join(rng.choice("abcdefghijklmnopqrstuvwxyz ") for _ in range(5000))
        self.assertIsNone(wd.periodic_tail(block * 4))


class Rules(unittest.TestCase):
    def reply(self, dog, events, chunk=97):
        s = dog.stream(); data = sse(events)
        for i in range(0, len(data), chunk):
            s.feed(data[i:i + chunk])
        s.close()

    def test_a_loop_cuts_the_reply_and_stops_the_sample_only_after_several(self):
        unit = "Wait, maybe the bug is elsewhere. Let me look at the parser once more. "
        dog = wd.Watchdog("observe")
        self.reply(dog, [text(unit) for _ in range(400)])
        self.assertEqual((dog.would_stop[0]["rule"], dog.loop_cuts, dog.stopped.is_set()), ("loop", 0, False))
        dog = wd.Watchdog()  # enforce is the default
        for n in range(1, wd.LOOP_STOP + 1):
            s = dog.stream(); s.feed(sse([text(unit) for _ in range(400)])); s.close()
            self.assertTrue(s.cut)
            self.assertEqual((dog.loop_cuts, dog.stopped.is_set()), (n, n == wd.LOOP_STOP))
        self.assertEqual((dog.reason, dog.evidence["rule"]), ("loop", "loop"))

    def test_a_cut_reply_ends_on_an_event_boundary_like_a_capped_reply(self):
        unit = "Wait, maybe the bug is elsewhere. Let me look at the parser once more. "
        events = [{"type": "content_block_start", "index": 0, "content_block": {"type": "thinking", "thinking": ""}}] + [
            {"type": "content_block_delta", "index": 0, "delta": {"type": "thinking_delta", "thinking": unit}} for _ in range(2000)]
        data = sse(events); s = wd.Watchdog().stream(); out = b""
        for i in range(0, len(data), 1013):
            out += s.feed(data[i:i + 1013])
        self.assertTrue(s.cut)
        self.assertTrue(out.endswith(b"\n\n"))
        self.assertLess(len(out), len(data) // 4)
        self.assertEqual(s.feed(b"data: {}\n\n"), b"")
        ending = [json.loads(l[5:]) for l in s.closing(123).split(b"\n") if l.startswith(b"data:")]
        self.assertEqual([e["type"] for e in ending], ["content_block_stop", "message_delta", "message_stop"])
        self.assertEqual((ending[0]["index"], ending[1]["delta"]["stop_reason"], ending[1]["usage"]["output_tokens"]), (0, "max_tokens", 123))

    def test_the_same_stream_gives_the_same_decision_however_it_is_chunked(self):
        unit = "I keep repeating the same pattern. Let me just call the tool directly. "
        data = sse([text("Some ordinary words first. ")] * 20 + [text(unit)] * 1000)
        sizes = set()
        for chunk in (1, 97, 4096, len(data)):
            s = wd.Watchdog().stream(); out = b""
            for i in range(0, len(data), chunk):
                out += s.feed(data[i:i + chunk])
            sizes.add((s.cut, len(out)))
        self.assertEqual(len(sizes), 1)

    def test_repetitive_tool_arguments_are_recorded_but_not_cut(self):
        dog = wd.Watchdog()
        s = dog.stream(["Write"])
        s.feed(sse([{"type": "content_block_start", "index": 0, "content_block": {"type": "tool_use", "name": "Write"}}] + [
            {"type": "content_block_delta", "index": 0, "delta": {"type": "input_json_delta", "partial_json": "0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0\\n"}} for _ in range(2000)]))
        s.close()
        self.assertFalse(s.cut)
        self.assertEqual(([f["rule"] for f in dog.would_stop], dog.loop_cuts, dog.stopped.is_set()), (["loop_args"], 0, False))

    def test_tool_names_are_counted_against_the_declared_tools(self):
        dog = wd.Watchdog()
        s = dog.stream(["Bash", "Read"])
        s.feed(sse([{"type": "content_block_start", "index": i, "content_block": {"type": "tool_use", "name": n}}
                    for i, n in enumerate(["Bash", "bash", "bash", "read", "Search"])]))
        s.close()
        self.assertEqual(dog.summary()["tool_names"], {"calls": 5, "exact": 1, "wrong_case": {"bash": 2, "read": 1}, "undeclared": {"Search": 1}})

    def test_repeated_identical_replies(self):
        dog = wd.Watchdog()
        for n in range(1, wd.REPEAT_STOP):
            self.reply(dog, [text("Let me run the tests.")])
            self.assertEqual(len(dog.would_stop), max(0, n - wd.REPEATS + 1))
        self.assertFalse(dog.stopped.is_set())
        self.reply(dog, [text("Let me run the tests.")])
        self.assertEqual((dog.reason, dog.evidence["rule"]), ("loop", "repeat"))

    def test_empty_replies(self):
        dog = wd.Watchdog("enforce")
        for _ in range(wd.EMPTY):
            self.reply(dog, [{"type": "message_start"}, {"type": "message_stop"}])
        self.assertEqual(dog.evidence["rule"], "empty")

    def test_tool_calls_are_not_empty_and_varied_work_does_not_fire(self):
        dog = wd.Watchdog("enforce")
        for i in range(10):
            self.reply(dog, [{"type": "content_block_start", "content_block": {"type": "tool_use", "name": "Bash"}},
                             {"type": "content_block_delta", "delta": {"type": "input_json_delta", "partial_json": f'{{"command": "pytest -k t{i}"}}'}}])
        self.assertFalse(dog.would_stop)

    def test_stall_is_recorded_as_stall(self):
        dog = wd.Watchdog("enforce", 60)
        dog.fire("stall", {"silent_seconds": 60})
        self.assertEqual(dog.reason, "stall")
        self.assertEqual(dog.summary()["stopped"], "stall")


if __name__ == "__main__":
    unittest.main()


class GatewayEnforcement(unittest.TestCase):
    def test_gateway_cuts_looping_replies_then_stops_the_sample(self):
        import tempfile, threading
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        from urllib.error import HTTPError
        from urllib.request import Request, urlopen
        import inference
        unit = "Hmm, let me reconsider the approach from the start again. "
        sent = [0]

        class Upstream(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]))
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                try:
                    for _ in range(5000):  # far more than the detector needs
                        self.wfile.write(sse([text(unit)])); self.wfile.flush(); sent[0] += 1
                except OSError:
                    pass

        upstream = ThreadingHTTPServer(("127.0.0.1", 0), Upstream)
        threading.Thread(target=upstream.serve_forever, daemon=True).start()
        self.addCleanup(upstream.server_close); self.addCleanup(upstream.shutdown)
        endpoint = inference.Endpoint(f"http://127.0.0.1:{upstream.server_port}", "m", "k")
        dog = wd.Watchdog("enforce", 60)
        policy = {"max_output_tokens": 1000, "thinking_tokens": None, "thinking_mode": "adaptive", "effort": "high"}
        with tempfile.TemporaryDirectory() as folder, inference.gateway(endpoint, Path(folder), False, policy, dog) as (port, token):
            def call():
                return urlopen(Request(f"http://127.0.0.1:{port}/v1/messages", headers={"x-api-key": token},
                                       data=json.dumps({"model": "m", "messages": []}).encode()), timeout=30).read()
            for n in range(1, wd.LOOP_STOP + 1):
                body = call()
                self.assertLess(body.count(b"content_block_delta"), 5000)
                # Each cut reply reaches the agent as a complete reply that ended at a cap.
                self.assertTrue(body.rstrip().endswith(b'data: {"type": "message_stop"}'))
                self.assertIn(b'"stop_reason": "max_tokens"', body)
                self.assertEqual((dog.loop_cuts, dog.stopped.is_set()), (n, n == wd.LOOP_STOP))
            self.assertEqual(dog.reason, "loop")
            with self.assertRaises(HTTPError) as refused:
                call()
            self.assertEqual(refused.exception.code, 503)
            log = [json.loads(l) for l in (Path(folder) / "inference.jsonl").read_text().splitlines()]
            self.assertEqual([bool(r.get("loop_cut")) for r in log[:wd.LOOP_STOP]], [True] * wd.LOOP_STOP)
            self.assertEqual(log[wd.LOOP_STOP - 1]["watchdog_stopped"], "loop")
            saved = (Path(folder) / log[0]["response_file"]).read_bytes()
            self.assertIn(b": reply cut by the watchdog", saved)
