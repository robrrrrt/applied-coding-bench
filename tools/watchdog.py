"""Detect coding samples that cannot finish: output loops, repeated or empty replies, stalled streams.

The gateway feeds every streamed /v1/messages response through one Watchdog per sample. In
`observe` mode (the default) it only records what it would have done. In `enforce` mode (a profile
with "watchdog": "enforce", meant for slow offloaded configurations with long deadlines) a rule
that fires stops the sample, which is then recorded as `loop` or `stall` instead of running on
until its deadline.

Rules:
- loop: the text being generated ends in a run of at least LOOP_CHARS characters that repeats with
  a period of at most MAX_PERIOD characters, at least MIN_REPEATS times (checked while streaming).
- repeat: the same non-empty reply (thinking, text and tool calls) arrives REPEATS times.
- empty: EMPTY consecutive replies carry no thinking, text or tool call.
- stall: no bytes arrive for `stall_seconds` during a response (enforce mode only, set by the gateway).
"""

import hashlib
import json
import threading

LOOP_CHARS = 16000
MAX_PERIOD = 2000
MIN_REPEATS = 8
MATCH = 0.98
REPEATS = 4
EMPTY = 3
CHECK_EVERY = 2000  # characters of new output between loop checks


def periodic_tail(text, min_chars=LOOP_CHARS, max_period=MAX_PERIOD, min_repeats=MIN_REPEATS, match=MATCH):
    """Return the period if the last `min_chars` of text repeat with a short period, else None."""
    if len(text) < min_chars:
        return None
    tail = text[-min_chars:]
    probe = tail[-64:]
    end = len(tail) - 64
    tried = 0
    # Candidate periods: distances back to earlier copies of the final 64 characters.
    while tried < 12:
        at = tail.rfind(probe, 0, end + 63)
        if at < 0:
            return None
        period = len(tail) - 64 - at
        end = at
        tried += 1
        if period < 1:
            continue
        if period > max_period:
            return None
        if min_chars // period < min_repeats:
            continue
        same = sum(1 for i in range(period, len(tail), 7) if tail[i] == tail[i - period])
        total = len(range(period, len(tail), 7))
        if total and same / total >= match:
            return period
    return None


class Watchdog:
    def __init__(self, mode="observe", stall_seconds=1800):
        self.mode = mode
        self.stall_seconds = stall_seconds
        self.lock = threading.Lock()
        self.stopped = threading.Event()
        self.reason = None
        self.evidence = None
        self.would_stop = []  # every rule that fired, in observe and enforce mode
        self.seen = {}
        self.empty_run = 0
        self.replies = 0

    @property
    def enforcing(self):
        return self.mode == "enforce"

    def fire(self, rule, evidence):
        with self.lock:
            self.would_stop.append({"rule": rule, "reply": self.replies, **evidence})
            if self.enforcing and not self.stopped.is_set():
                self.reason = "stall" if rule == "stall" else "loop"
                self.evidence = {"rule": rule, **evidence}
                self.stopped.set()

    def stream(self):
        return _Stream(self)

    def summary(self):
        return {"mode": self.mode, "replies": self.replies, "fired": self.would_stop,
                "stopped": self.reason, "evidence": self.evidence}


class _Stream:
    """Parses one SSE response as it passes through the gateway."""

    def __init__(self, dog):
        self.dog = dog
        self.buffer = b""
        self.text = []
        self.size = 0
        self.checked = 0
        self.tools = []
        self.looped = False

    def feed(self, chunk):
        self.buffer += chunk
        *lines, self.buffer = self.buffer.split(b"\n")
        for line in lines:
            if not line.startswith(b"data:"):
                continue
            try:
                event = json.loads(line[5:])
            except ValueError:
                continue
            if not isinstance(event, dict):
                continue
            kind = event.get("type")
            if kind == "content_block_delta":
                delta = event.get("delta") or {}
                piece = delta.get("text") or delta.get("thinking") or delta.get("partial_json") or ""
                if piece:
                    self.text.append(piece)
                    self.size += len(piece)
            elif kind == "content_block_start":
                block = event.get("content_block") or {}
                if block.get("type") == "tool_use":
                    self.tools.append(block.get("name"))
        if not self.looped and self.size - self.checked >= CHECK_EVERY:
            self.checked = self.size
            joined = "".join(self.text)
            self.text = [joined]
            period = periodic_tail(joined)
            if period:
                self.looped = True
                self.dog.fire("loop", {"period_chars": period, "output_chars": self.size,
                                       "tail": joined[-min(400, period * 2):]})

    def close(self):
        dog = self.dog
        joined = "".join(self.text)
        with dog.lock:
            dog.replies += 1
            empty = not joined.strip() and not self.tools
            dog.empty_run = dog.empty_run + 1 if empty else 0
            digest = None
            if not empty:
                digest = hashlib.sha256((joined + "\0" + json.dumps(self.tools)).encode()).hexdigest()
                dog.seen[digest] = dog.seen.get(digest, 0) + 1
            run, count = dog.empty_run, dog.seen.get(digest, 0) if digest else 0
        if run >= EMPTY:
            dog.fire("empty", {"consecutive": run})
        if count >= REPEATS:
            dog.fire("repeat", {"times": count, "reply_sha256": digest})
