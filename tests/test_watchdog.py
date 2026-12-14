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

    def test_loop_stops_only_when_enforcing(self):
        unit = "Wait, maybe the bug is elsewhere. Let me look at the parser once more. "
        for mode, stops in (("observe", False), ("enforce", True)):
            dog = wd.Watchdog(mode)
            self.reply(dog, [text(unit) for _ in range(400)])
            self.assertEqual(dog.stopped.is_set(), stops)
            self.assertEqual(dog.would_stop[0]["rule"], "loop")
            self.assertEqual(dog.reason, "loop" if stops else None)

    def test_repeated_identical_replies(self):
        dog = wd.Watchdog("enforce")
        for _ in range(wd.REPEATS - 1):
            self.reply(dog, [text("Let me run the tests.")])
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
    def test_gateway_cuts_a_looping_stream_and_refuses_more_requests(self):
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
            body = call()
            self.assertTrue(dog.stopped.is_set())
            self.assertEqual(dog.reason, "loop")
            self.assertLess(body.count(b"content_block_delta"), 5000)
            with self.assertRaises(HTTPError) as refused:
                call()
            self.assertEqual(refused.exception.code, 503)
            log = [json.loads(l) for l in (Path(folder) / "inference.jsonl").read_text().splitlines()]
            self.assertEqual(log[0]["watchdog_stopped"], "loop")
