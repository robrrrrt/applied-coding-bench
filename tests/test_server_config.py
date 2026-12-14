import contextlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest import mock
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import bench
import catalog
import inference
import server_config


class FakeAdmin:
    def __init__(self, server, model):
        self.values, self.settings, self.calls = dict(server), dict(model), []
        self.endpoint = type("E", (), {"model": "m"})()

    def entry(self):
        return {"id": "m", "settings": dict(self.settings)}

    def server(self):
        return dict(self.values)

    def write_model(self, values):
        self.calls.append("model")
        self.settings.update(values)

    def write_server(self, values):
        self.calls.append("server")
        self.values.update(values)

    def unload(self):
        self.calls.append("unload")


def row(fixture_id):
    return next(r for r in catalog.catalog()["fixtures"] if r["id"] == fixture_id)


def policy(fixture_id="002"):
    return bench.effective(row(fixture_id), {"profile": {"name": "standard"}}, "on", 3, 4)


def matching():
    return server_config.expected_server(4), server_config.expected_model(policy(), 1, {})


class ConfigurationTest(unittest.TestCase):
    def test_every_server_setting_can_be_written(self):
        custom = {"tier": "custom", "ceiling_gb": 38}
        self.assertEqual(set(server_config.expected_server(4, custom)), set(server_config.SERVER_FIELDS))

    def test_profile_memory_guard_is_applied_then_reverted(self):
        server, model = matching()
        original = {**server, "memory.memory_guard_custom_ceiling_gb": 0.0}
        admin = FakeAdmin(original, model)
        custom = {"tier": "custom", "ceiling_gb": 38}
        with tempfile.TemporaryDirectory() as folder:
            configuration = server_config.Configuration(None, 1, 4, "revert", Path(folder) / "previous.json",
                                                        admin=admin, memory_guard=custom)
            configuration.apply(policy())
            self.assertEqual((admin.values["memory.memory_guard_tier"], admin.values["memory.memory_guard_custom_ceiling_gb"]),
                             ("custom", 38.0))
            configuration.restore()
        self.assertEqual(admin.values, original)
        # The standard definition does not pin the custom ceiling, so a leftover value is not a difference.
        self.assertEqual(server_config.Configuration(None, 1, 4, admin=FakeAdmin(original, model)).check(policy())["server"], {})

    def test_default_rejects_a_difference_and_changes_nothing(self):
        server, model = matching()
        admin = FakeAdmin({**server, "scheduler.prefill_priority": "speed"}, {**model, "temperature": 1.0})
        configuration = server_config.Configuration(None, 1, 4, admin=admin)
        with self.assertRaisesRegex(server_config.Mismatch, "temperature is 1.0, needs 0.6") as caught:
            configuration.apply(policy())
        self.assertIn("prefill_priority", str(caught.exception))
        self.assertEqual(admin.calls, [])

    def test_matching_server_passes(self):
        admin = FakeAdmin(*matching())
        server_config.Configuration(None, 1, 4, admin=admin).apply(policy())
        self.assertEqual(admin.calls, [])

    def test_extra_features_and_overrides_are_differences(self):
        server, model = matching()
        admin = FakeAdmin(server, {**model, "dflash_enabled": True, "min_p": 0.1})
        found = server_config.Configuration(None, 1, 4, admin=admin).check(policy())
        self.assertEqual(set(found["model"]), {"dflash_enabled", "min_p"})

    def test_revert_restores_original_values_across_batches(self):
        server, model = matching()
        original_server = {**server, "scheduler.max_concurrent_requests": 8}
        original_model = {**model, "temperature": 1.0}
        for mode, restored in (("revert", True), ("keep", False)):
            admin = FakeAdmin(original_server, original_model)
            with tempfile.TemporaryDirectory() as folder:
                configuration = server_config.Configuration(None, 1, 4, mode, Path(folder) / "previous.json", admin=admin)
                configuration.apply(policy("002"))
                configuration.apply(policy("001"))  # A second batch with a different output limit.
                configuration.restore()
                saved = json.loads((Path(folder) / "previous.json").read_text())["previous"]
            self.assertEqual(saved["model"]["temperature"], 1.0)
            self.assertEqual(admin.values == original_server, restored)
            self.assertEqual(admin.settings.get("temperature") == 1.0, restored)
            self.assertEqual(admin.settings.get("max_tokens") == original_model["max_tokens"], restored)


class UnloadTest(unittest.TestCase):
    def test_waits_for_a_queued_unload(self):
        admin = server_config.Admin(SimpleNamespace(model="m"))
        states = [True, True, True, False]
        calls = []
        with mock.patch.object(admin, "entry", lambda: {"loaded": states.pop(0)}), \
                mock.patch.object(admin, "call", lambda *a, **k: calls.append(a)), \
                mock.patch.object(server_config.time, "sleep"):
            admin.unload()
        self.assertEqual((len(calls), states), (1, []))


class BatchTest(unittest.TestCase):
    def test_different_budgets_do_not_share_a_batch(self):
        self.assertNotEqual(bench.batch_key(policy("001")), bench.batch_key(policy("002")))
        self.assertEqual(bench.batch_key(policy("002")), bench.batch_key(policy("003")))

    def run_jobs(self, kind, concurrency, max_guests):
        running, peak, lock, saved = [0], [0], threading.Lock(), []

        def fake(*args):
            with lock:
                running[0] += 1
                peak[0] = max(peak[0], running[0])
            time.sleep(0.05)
            with lock:
                running[0] -= 1
            return {"outcome": "pass"}

        with tempfile.TemporaryDirectory() as folder, mock.patch.object(bench, "coding", fake), \
                mock.patch.object(bench, "response", fake), contextlib.redirect_stdout(io.StringIO()):
            jobs = [({"kind": kind, "policy": {}}, n, f"job-{n}") for n in range(8)]
            bench.run_batch({}, {}, jobs, SimpleNamespace(), Path(folder), lambda *a, **k: saved.append(a[3]),
                            concurrency, max_guests)
        self.assertEqual(len(saved), 8)
        return peak[0]

    def test_concurrency_limits_requests_and_guests(self):
        self.assertEqual(self.run_jobs("response", 4, 2), 4)
        self.assertEqual(self.run_jobs("coding", 4, 2), 2)
        self.assertEqual(self.run_jobs("response", 1, 2), 1)

    def test_one_guest_agent_can_use_every_slot(self):
        running, peak, lock = [0], [0], threading.Lock()

        class Upstream(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]))
                with lock:
                    running[0] += 1
                    peak[0] = max(peak[0], running[0])
                time.sleep(0.2)
                with lock:
                    running[0] -= 1
                self.send_response(200)
                self.send_header("Content-Length", "2")
                self.end_headers()
                self.wfile.write(b"{}")

        upstream = ThreadingHTTPServer(("127.0.0.1", 0), Upstream)
        threading.Thread(target=upstream.serve_forever, daemon=True).start()
        self.addCleanup(upstream.server_close)
        self.addCleanup(upstream.shutdown)
        endpoint = inference.Endpoint(f"http://127.0.0.1:{upstream.server_port}", "m", "k")
        endpoint.slots = threading.BoundedSemaphore(3)
        with tempfile.TemporaryDirectory() as folder, inference.gateway(
                endpoint, Path(folder), False, {**policy(), "concurrency": 3}) as (port, token):
            def send():
                request = Request(f"http://127.0.0.1:{port}/v1/messages", headers={"x-api-key": token},
                                  data=json.dumps({"model": "m", "messages": []}).encode())
                urlopen(request, timeout=30).read()

            threads = [threading.Thread(target=send) for _ in range(6)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
        self.assertEqual(peak[0], 3)


if __name__ == "__main__":
    unittest.main()
