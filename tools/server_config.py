"""The exact oMLX server and model configuration a run requires: check it, apply it, restore it.

Server-wide values come from `server_profile` in environment.json plus --max-concurrent-requests; model
values come from the fixture policy and the model's configured expert residency. Settings are
read and written through oMLX's admin API, so changes take effect without a restart.
"""
import json
import math
import time
from urllib.parse import quote
from urllib.request import Request, urlopen

from deployment import environment
from fixture import write_json

# Features that change answers or timing: must be off.
OFF = ("force_sampling", "mtp_enabled", "vlm_mtp_enabled", "turboquant_kv_enabled", "specprefill_enabled",
       "dflash_enabled", "loopcd_enabled", "guided_grammar_enabled", "constrained_tool_calls",
       "qwen35_ane_prefill_enabled", "a8_prefill_enabled", "activation_fp16_enabled", "moe_gate_up_fusion_enabled")
# Overrides that must not be set at all, so the model's own defaults apply.
UNSET = ("min_p", "presence_penalty", "chat_template_kwargs", "forced_ct_kwargs", "preserve_thinking",
         "cache_reasoning_output", "max_tool_result_tokens", "model_type_override", "reasoning_parser",
         "lora_adapter", "external_engine", "index_cache_freq", "gpu_power_limit_w", "prefill_helper_node_id")
# Server setting -> field name accepted by POST /admin/api/global-settings.
SERVER_FIELDS = {
    "scheduler.max_concurrent_requests": "max_concurrent_requests",
    "scheduler.prefill_priority": "prefill_priority",
    "scheduler.chunked_prefill": "chunked_prefill",
    "scheduler.concurrent_priority": "concurrent_priority",
    "scheduler.decode_fairness": "decode_fairness",
    "memory.prefill_memory_guard": "memory_prefill_memory_guard",
    "memory.memory_guard_tier": "memory_guard_tier",
    "memory.memory_guard_custom_ceiling_gb": "memory_guard_custom_ceiling_gb",
    "cache.enabled": "cache_enabled",
    "sampling.repetition_penalty": "sampling_repetition_penalty",
}


class Mismatch(ValueError):
    pass


def expected_server(concurrency, memory_guard=None):
    """The server profile, with a named profile's memory guard (tier, custom ceiling) if it sets one."""
    want = {**environment()["server_profile"], "scheduler.max_concurrent_requests": concurrency}
    if memory_guard:
        want["memory.memory_guard_tier"] = memory_guard["tier"]
        if memory_guard["tier"] == "custom":
            want["memory.memory_guard_custom_ceiling_gb"] = float(memory_guard["ceiling_gb"])
    return want


def expected_model(policy, fraction, entry, constrained_tool_calls=False, trust_remote_code=False, draft_model=None):
    """Required settings for one model under one fixture policy. `entry` is oMLX's model listing.

    `constrained_tool_calls` comes from the model definition: on only for models whose native
    tool-call format needs it to produce valid calls. `trust_remote_code` also comes from the model
    definition: on only for a checkpoint that needs its own Python and that the user trusts.
    `draft_model`, also from the model definition, is the path of a block drafter (oMLX's DFlash)
    to serve the model with; without it the drafter stays off."""
    want = {key: False for key in OFF}
    want.update({key: None for key in UNSET})
    want.update(max_context_window=policy["context_tokens"], max_tokens=policy["max_output_tokens"],
                temperature=policy["temperature"], top_p=policy["top_p"], top_k=policy["top_k"],
                repetition_penalty=None, enable_thinking=True,
                thinking_budget_enabled=policy.get("thinking_tokens") is not None,
                moe_expert_offload_enabled=fraction < 1)
    want["constrained_tool_calls"] = bool(constrained_tool_calls)
    if policy.get("thinking_tokens") is not None:
        want["thinking_budget_tokens"] = policy["thinking_tokens"]
    if fraction < 1:
        want["moe_expert_offload_resident_fraction"] = fraction
    if entry.get("qwen4_ple_ssd_offload_supported"):
        want["qwen4_ple_ssd_offload"] = True
    want["trust_remote_code"] = bool(trust_remote_code)
    if draft_model:
        want["dflash_enabled"] = True
        want["dflash_draft_model"] = draft_model
    return want


def matches(key, want, have):
    if key in OFF and want is False:
        return not have
    if key in OFF:
        return bool(have) == want
    if key == "trust_remote_code" or key == "thinking_budget_enabled" or key == "moe_expert_offload_enabled":
        return bool(have) == want
    if key == "repetition_penalty":
        return have in (None, 1.0)
    if isinstance(want, float) and isinstance(have, (int, float)):
        return math.isclose(want, have, rel_tol=1e-9)
    return want == have


def differences(want, have):
    return {key: (have.get(key), value) for key, value in want.items() if not matches(key, value, have.get(key))}


class Admin:
    """The parts of oMLX's admin API the bench uses, authenticated with the server's API key."""

    def __init__(self, endpoint):
        self.endpoint = endpoint

    def call(self, path, method="GET", body=None, timeout=60):
        headers = self.endpoint.headers()
        if body is not None:
            headers["Content-Type"] = "application/json"
        request = Request(self.endpoint.url + path, method=method, headers=headers,
                          data=None if body is None else json.dumps(body).encode())
        with urlopen(request, timeout=timeout) as response:
            return json.load(response)

    def entry(self):
        for item in self.call("/admin/api/models")["models"]:
            if item["id"] == self.endpoint.model:
                return item
        raise Mismatch(f"The server does not list the model {self.endpoint.model}")

    def server(self):
        data = self.call("/admin/api/global-settings")
        return {key: data.get(key.split(".")[0], {}).get(key.split(".")[1]) for key in SERVER_FIELDS}

    def write_model(self, values):
        self.call(f"/admin/api/models/{quote(self.endpoint.model, safe='')}/settings", "PUT", values)

    def write_server(self, values):
        self.call("/admin/api/global-settings", "POST", {SERVER_FIELDS[k]: v for k, v in values.items()})

    def unload(self, timeout=300):
        if not self.entry().get("loaded"):
            return
        self.call(f"/admin/api/models/{quote(self.endpoint.model, safe='')}/unload", "POST", {}, timeout=timeout)
        # oMLX may only queue the unload. A request sent before it finishes is refused.
        deadline = time.monotonic() + timeout
        while self.entry().get("loaded"):
            if time.monotonic() > deadline:
                raise Mismatch("The model did not unload")
            time.sleep(1)

    def load(self):
        self.endpoint.request("/v1/models/" + quote(self.endpoint.model, safe="") + "/load", "POST", timeout=900)


class Configuration:
    """Check or set one model's configuration, remembering the values it replaces.

    mode None only checks. "revert" and "keep" write the required values; "revert"
    puts the previous values back when restore() is called.
    """

    def __init__(self, endpoint, fraction, concurrency, mode=None, record=None, admin=None, constrained_tool_calls=False,
                 memory_guard=None, trust_remote_code=False, draft_model=None):
        self.draft_model = draft_model
        self.admin = admin or Admin(endpoint)
        self.memory_guard = memory_guard
        self.fraction, self.concurrency, self.mode, self.record = fraction, concurrency, mode, record
        self.constrained_tool_calls = constrained_tool_calls
        self.trust_remote_code = trust_remote_code
        self.original = {"server": {}, "model": {}}

    def check(self, policy):
        entry = self.admin.entry()
        server = differences(expected_server(self.concurrency, self.memory_guard), self.admin.server())
        model = differences(expected_model(policy, self.fraction, entry, self.constrained_tool_calls, self.trust_remote_code, self.draft_model), entry.get("settings") or {})
        return {"server": server, "model": model}

    @staticmethod
    def describe(found):
        return "\n".join(f"  {scope}: {key} is {have!r}, needs {want!r}"
                         for scope in ("server", "model") for key, (have, want) in sorted(found[scope].items()))

    def require(self, policy):
        found = self.check(policy)
        if found["server"] or found["model"]:
            raise Mismatch("oMLX configuration differs from the run definition:\n" + self.describe(found))

    def apply(self, policy):
        """Make the server match the policy, or raise Mismatch."""
        if self.mode is None:
            self.require(policy)
            return
        found = self.check(policy)
        for scope in ("server", "model"):
            for key, (have, _) in found[scope].items():
                self.original[scope].setdefault(key, have)
        if self.record and (found["server"] or found["model"]):
            # Written before any change, so an interrupted run can be restored by hand.
            write_json(self.record, {"model": self.admin.endpoint.model, "previous": self.original, "mode": self.mode})
        if found["server"] or found["model"]:
            # Unloaded so the next load picks up every change.
            self.admin.unload()
        if found["server"]:
            self.admin.write_server({key: want for key, (_, want) in found["server"].items()})
        if found["model"]:
            self.admin.write_model({key: want for key, (_, want) in found["model"].items()})
        self.require(policy)

    def restore(self):
        if self.mode != "revert" or not (self.original["server"] or self.original["model"]):
            return
        self.admin.unload()
        if self.original["model"]:
            self.admin.write_model(dict(self.original["model"]))
        server = {k: v for k, v in self.original["server"].items() if v is not None}
        if server:
            self.admin.write_server(server)
        self.original = {"server": {}, "model": {}}
