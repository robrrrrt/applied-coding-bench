"""Detect coding samples that cannot finish: output loops, repeated or empty replies, stalled streams.

The gateway feeds every streamed /v1/messages response through one Watchdog per sample. Every rule
is plain arithmetic on the text and events of the stream: no model call and no person is involved,
and the same stream always gives the same decision, so a decision can be recomputed from the saved
response (`python3.12 tools/watchdog.py replay <results folder>`).

In `enforce` mode (the default) the watchdog acts; in `observe` mode it only records what it would
have done. The rules read standard Messages API events only and are the same for every model.

Rules (VERSION 2):
- loop: the reply's own words (text and thinking, not tool arguments) end in a run of at least
  LOOP_CHARS characters that repeats with a period of at most MAX_PERIOD characters, at least
  MIN_REPEATS times (checked while streaming). Enforced: the gateway ends that reply at once, the
  way the output cap would have ended it later, and the agent carries on. After LOOP_STOP such
  replies the sample stops as `loop`.
- loop_args: the same repetition inside tool arguments. Recorded only: a tool argument can be
  legitimately repetitive file content.
- repeat: the same non-empty reply (thinking, text and tool calls) arrives REPEATS times (recorded);
  at REPEAT_STOP times the sample stops as `loop`.
- empty: EMPTY consecutive replies carry no thinking, text or tool call; the sample stops as `loop`.
- stall: no bytes arrive for `stall_seconds` during a response; the sample stops as `stall`.

LOOP_STOP and REPEAT_STOP are twice the largest count seen in any sample that went on to pass, over
521 observed samples from nine model builds in three families (3 looped replies, 4 identical replies).

The watchdog also counts tool calls against the tools each request declared: exact matches, names
that differ only in case, and undeclared names.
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
VERSION = 2
LOOP_STOP = 6     # looped replies before the sample stops
REPEAT_STOP = 8   # identical replies before the sample stops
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
    def __init__(self, mode="enforce", stall_seconds=1800):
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
        self.looped_replies = 0
        self.loop_cuts = 0
        self.tool_names = {"calls": 0, "exact": 0, "wrong_case": {}, "undeclared": {}}

    @property
    def enforcing(self):
        return self.mode == "enforce"

    def fire(self, rule, evidence, stop=True):
        """Record a rule firing. `stop` says whether this firing ends the sample when enforcing."""
        with self.lock:
            self.would_stop.append({"rule": rule, "reply": self.replies, **evidence})
            if stop and self.enforcing and not self.stopped.is_set():
                self.reason = "stall" if rule == "stall" else "loop"
                self.evidence = {"rule": rule, **evidence}
                self.stopped.set()

    def stream(self, declared=None):
        """One reply. `declared` is the tool names of its request, for the tool-name counts."""
        return _Stream(self, declared)

    def summary(self):
        return {"version": VERSION, "mode": self.mode, "replies": self.replies, "fired": self.would_stop,
                "looped_replies": self.looped_replies, "loop_cuts": self.loop_cuts,
                "tool_names": self.tool_names, "stopped": self.reason, "evidence": self.evidence}


class _Stream:
    """Parses one SSE response as it passes through the gateway.

    feed() returns the bytes to pass on to the client: whole events only, so a reply the watchdog
    cuts ends on an event boundary. After a cut, `cut` is set and closing() gives the events that
    end the reply."""

    def __init__(self, dog, declared=None):
        self.dog = dog
        self.declared = None if declared is None else [d for d in declared if isinstance(d, str)]
        self.buffer = b""
        self.words = []       # text and thinking: the reply's own words
        self.args = []        # tool arguments
        self.size = {"words": 0, "args": 0}
        self.checked = {"words": 0, "args": 0}
        self.fired = {"words": False, "args": False}
        self.tools = []
        self.open = None      # index of the content block being written
        self.cut = False

    def feed(self, chunk):
        if self.cut:
            return b""
        self.buffer += chunk.replace(b"\r\n", b"\n")
        *events, self.buffer = self.buffer.split(b"\n\n")
        out = []
        for raw in events:
            out.append(raw + b"\n\n")
            for line in raw.split(b"\n"):
                if line.startswith(b"data:"):
                    self._event(line[5:])
            if self.cut:
                self.buffer = b""
                break
        return b"".join(out)

    def rest(self):
        """Bytes after the last whole event, passed on when the upstream ends by itself."""
        rest, self.buffer = self.buffer, b""
        return rest

    def _event(self, data):
        try:
            event = json.loads(data)
        except ValueError:
            return
        if not isinstance(event, dict):
            return
        kind = event.get("type")
        if kind == "content_block_start":
            self.open = event.get("index")
            block = event.get("content_block") or {}
            if block.get("type") == "tool_use":
                self.tools.append(block.get("name"))
        elif kind == "content_block_stop":
            self.open = None
        elif kind == "content_block_delta":
            delta = event.get("delta") or {}
            words = delta.get("text") or delta.get("thinking") or ""
            args = delta.get("partial_json") or ""
            if words:
                self.words.append(words); self.size["words"] += len(words); self._check("words", self.words)
            if args:
                self.args.append(args); self.size["args"] += len(args); self._check("args", self.args)

    def _check(self, kind, parts):
        if self.fired[kind] or self.size[kind] - self.checked[kind] < CHECK_EVERY:
            return
        self.checked[kind] = self.size[kind]
        joined = "".join(parts)
        parts[:] = [joined]
        period = periodic_tail(joined)
        if not period:
            return
        self.fired[kind] = True
        dog = self.dog
        evidence = {"period_chars": period, "output_chars": self.size[kind], "tail": joined[-min(400, period * 2):]}
        if kind == "args":
            dog.fire("loop_args", evidence, stop=False)
            return
        with dog.lock:
            dog.looped_replies += 1
            count = dog.looped_replies
            if dog.enforcing:
                dog.loop_cuts += 1
                self.cut = True
        dog.fire("loop", {**evidence, "looped_replies": count}, stop=count >= LOOP_STOP)

    def closing(self, output_tokens=0):
        """The events that end a cut reply: the same ones a reply that reaches the output cap ends with."""
        events = []
        if self.open is not None:
            events.append(("content_block_stop", {"type": "content_block_stop", "index": self.open}))
        events.append(("message_delta", {"type": "message_delta", "delta": {"stop_reason": "max_tokens", "stop_sequence": None},
                                         "usage": {"output_tokens": output_tokens}}))
        events.append(("message_stop", {"type": "message_stop"}))
        return b"".join(b"event: " + name.encode() + b"\ndata: " + json.dumps(body).encode() + b"\n\n" for name, body in events)

    def text(self):
        return "".join(self.words) + "".join(self.args)

    def close(self):
        dog = self.dog
        joined = self.text()
        with dog.lock:
            dog.replies += 1
            names = dog.tool_names
            for name in self.tools:
                names["calls"] += 1
                if self.declared is None or name in self.declared:
                    names["exact"] += 1
                elif isinstance(name, str) and name.lower() in {d.lower() for d in self.declared}:
                    names["wrong_case"][name] = names["wrong_case"].get(name, 0) + 1
                else:
                    names["undeclared"][str(name)] = names["undeclared"].get(str(name), 0) + 1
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
            dog.fire("repeat", {"times": count, "reply_sha256": digest}, stop=count >= REPEAT_STOP)


def replay(folder, mode="observe"):
    """Run the rules over one sample's saved responses, in request order. Returns the summary."""
    from pathlib import Path
    folder = Path(folder); dog = Watchdog(mode)
    log = folder / "inference.jsonl"
    for line in log.read_text().splitlines() if log.exists() else []:
        r = json.loads(line)
        path = folder / (r.get("response_file") or "")
        if r.get("endpoint") != "/v1/messages" or not path.is_file() or dog.stopped.is_set():
            continue
        stream = dog.stream(r.get("tools"))
        with path.open("rb") as f:
            while (chunk := f.read(65536)) and not stream.cut:
                stream.feed(chunk)
        stream.close()
    return dog.summary()


if __name__ == "__main__":
    import sys
    from pathlib import Path
    if len(sys.argv) < 3 or sys.argv[1] != "replay":
        sys.exit("usage: watchdog.py replay <results folder> [observe|enforce]")
    for log in sorted(Path(sys.argv[2]).rglob("inference.jsonl")):
        s = replay(log.parent, sys.argv[3] if len(sys.argv) > 3 else "observe")
        s["fired"] = [{k: v for k, v in f.items() if k != "tail"} for f in s["fired"]]
        s.pop("evidence")
        print(json.dumps({"sample": str(log.parent), **s}))
