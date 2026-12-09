"""Observe the pinned thinking-budget processor in benchmark server children only.

This records state transitions; it does not change logits, budgets or sampling.
"""
import json
import os
from pathlib import Path
import sys
import time

folder = os.environ.get("ACB_BUDGET_AUDIT")
if folder:
    root = Path(folder)
    root.mkdir(parents=True, exist_ok=True)

    def emit(event, **data):
        with (root / "events.jsonl").open("a") as stream:
            stream.write(json.dumps({"event": event, "time": time.time(), **data}) + "\n")

    try:
        from omlx.api.thinking import ThinkingBudgetProcessor as Processor
        original_init = Processor.__init__
        original_force = Processor._force_next_token
        original_call = Processor.__call__

        def init(self, *args, **kwargs):
            original_init(self, *args, **kwargs)
            # The scheduler builds each processor with its request in scope, so
            # concurrent requests stay distinguishable.
            request = sys._getframe(1).f_locals.get("request")
            self._acb_request = getattr(request, "request_id", None)
            self._acb_hit = False
            emit("budget_created", request=self._acb_request, budget=self._budget)

        def force(self, logits, mx):
            if not self._acb_hit:
                self._acb_hit = True
                emit("thinking_limit", request=self._acb_request, budget=self._budget,
                     thinking_positions=self._thinking_tokens)
            return original_force(self, logits, mx)

        def call(self, tokens, logits):
            before = self._done
            result = original_call(self, tokens, logits)
            if not before and self._done:
                emit("thinking_closed", request=self._acb_request, budget=self._budget,
                     forced=self._acb_hit, thinking_positions=self._thinking_tokens)
            return result

        Processor.__init__ = init
        Processor._force_next_token = force
        Processor.__call__ = call
        emit("observer_ready")
    except Exception as error:
        emit("observer_error", error=type(error).__name__ + ": " + str(error))
