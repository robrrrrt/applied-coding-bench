"""Start a private oMLX server process with benchmark settings, and check expert placement."""

import contextlib
import json
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import time

from deployment import CHECKPOINTS, environment, sha256, verify
from fixture import ROOT, write_json
import storage
from inference import Endpoint

WINDOW = 131072
OMLX = "/Applications/oMLX.app/Contents/MacOS/omlx-cli"


def trusted_code(checkpoint):
    """Allow checkpoint-supplied Python only when the checkpoint pins list it and its bytes match."""
    pins = json.loads(CHECKPOINTS.read_text())["checkpoints"].get(checkpoint.name, {})
    names = pins.get("trusted_code")
    if not names:
        return False
    verify("trusted checkpoint code", {n: pins["files_sha256"][n] for n in names},
           {n: sha256(checkpoint / n) for n in names})
    return True


@contextlib.contextmanager
def fresh_server(checkpoint, fraction, base, cli, *, max_tokens=32768, thinking_budget=None, keep_cache=False, concurrency=1,
                 constrained_tool_calls=False, temperature=0.6, top_p=0.95, top_k=20):
    base.mkdir(parents=True, exist_ok=False, mode=0o700)
    storage.mark(base, "omlx-runtime")
    model = checkpoint.name
    shape = json.loads((checkpoint / "config.json").read_text())
    weights = base / "models"
    weights.mkdir()
    (weights / model).symlink_to(checkpoint.resolve(), target_is_directory=True)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    secret = secrets.token_hex(32)
    policy = {"max_context_window": WINDOW, "max_tokens": max_tokens, "temperature": temperature,
              "top_p": top_p, "top_k": top_k, "mtp_enabled": False, "vlm_mtp_enabled": False,
              "moe_expert_offload_enabled": fraction < 1, "moe_expert_offload_resident_fraction": fraction,
              "turboquant_kv_enabled": False, "moe_gate_up_fusion_enabled": False,
              "enable_thinking": True, "force_sampling": False}
    policy["constrained_tool_calls"] = bool(constrained_tool_calls)
    if thinking_budget is not None:
        policy.update(thinking_budget_enabled=True, thinking_budget_tokens=thinking_budget)
    if trusted_code(checkpoint):
        policy["trust_remote_code"] = True
    if shape["model_type"] == "qwen4_exp" or (shape["model_type"] == "qwen4_moe" and shape.get("text_config", {}).get("ple_layer_ids")):

        policy["qwen4_ple_ssd_offload"] = True
    write_json(base / "model_settings.json", {"version": 3, "models": {model: policy}})
    profile = environment()["server_profile"]
    config = {"version": "1.0", "auth": {"api_key": secret},
              "server": {"host": "127.0.0.1", "port": port},
              "scheduler": {"max_concurrent_requests": concurrency, "prefill_priority": "context",
                            "chunked_prefill": True, "concurrent_priority": "decode", "decode_fairness": True},
              "memory": {"prefill_memory_guard": profile["memory.prefill_memory_guard"],
                         "memory_guard_tier": profile["memory.memory_guard_tier"]},
              "sampling": {"max_context_window": WINDOW, "max_tokens": max_tokens,
                           "temperature": temperature, "top_p": top_p, "top_k": top_k}}
    write_json(base / "settings.json", config)
    endpoint = Endpoint(f"http://127.0.0.1:{port}", model, secret)
    cmd = [cli, "serve", "--base-path", str(base), "--model-dir", str(weights),
           "--host", "127.0.0.1", "--port", str(port)]
    audit = base / "budget-audit"
    audit.mkdir()
    endpoint.audit_dir = audit
    observer = str(ROOT / "tools/runtime_observer")
    resources = Path(cli).resolve().parents[1] / "Resources"
    python_root = resources / "Python/cpython-3.11"
    site = resources / "Python/framework-mlx-base/lib/python3.11/site-packages"
    env = dict(os.environ, ACB_BUDGET_AUDIT=str(audit.resolve()),
               PYTHONHOME=str(python_root), PYTHONDONTWRITEBYTECODE="1",
               PYTHONPATH=os.pathsep.join((str(resources), str(site), observer)))
    # Same bundled interpreter, environment and backend as omlx-cli; its
    # installed sitecustomize runs first, then the logging-only observer.
    cmd = [str(python_root / "bin/python3"), str(ROOT / "tools/observed_server.py"), *cmd[1:]]
    with (base / "worker.log").open("wb") as log:
        proc = subprocess.Popen(cmd, stdout=log, stderr=log, env=env)
    try:
        for _ in range(150):
            if proc.poll() is not None:
                raise RuntimeError(f"Server exited during startup. Inspect {base / 'worker.log'}")
            try:
                status = endpoint.status()
            except (OSError, KeyError, StopIteration, ValueError):
                time.sleep(1)
                continue
            if status["id"] != model or status["loaded"] or status.get("max_context_window") != WINDOW:
                raise RuntimeError("Server did not start cold with the selected model and window")
            break
        else:
            raise TimeoutError("Server did not become ready")
        yield endpoint
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=35)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        # The process has exited, so its cache is no longer in use. Timing during
        # the session is unaffected because the cache stays until here.
        if not keep_cache:
            storage.remove_cache(base)


def check_placement(row, shape, policy, log):
    text = shape.get("text_config", shape)
    verify("expert count", row["total_experts"], text.get("num_experts", text.get("num_local_experts")))
    fraction = row["resident_experts"] / row["total_experts"]
    for key, expected in {"max_context_window": WINDOW, "mtp_enabled": False,
                          "vlm_mtp_enabled": False, "turboquant_kv_enabled": False,
                          "enable_thinking": True, "moe_expert_offload_enabled": fraction < 1,
                          "moe_expert_offload_resident_fraction": fraction}.items():
        verify(key, expected, policy.get(key))
    if row["ple_ssd"] and not re.search(r"Qwen4-Exp PLE mode for .*: mmap$", log, re.M):
        raise ValueError("Runtime did not confirm the SSD-backed PLE table")
    if fraction < 1:
        layers = text["num_hidden_layers"]
        expected = f"moe expert offload: wrapped {layers} layers at {100*fraction:.1f}% residency"
        native = f"moe expert offload active ({layers} layers)" in log and "moe expert offload: wrapped " not in log
        if expected not in log and not native:
            raise ValueError("Runtime did not confirm requested expert residency")
    elif re.search(r"moe expert offload(?: active|: wrapped)|forc(?:ed|ing) expert offload", log, re.I):
        raise ValueError("Full-residency configuration activated expert offload")
