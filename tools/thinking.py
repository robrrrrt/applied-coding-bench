"""How many tokens each request spent thinking, where that number came from, and whether the budget was hit.

Sources, best first:
  observed  the bench's observer inside a managed oMLX server counted the positions
  reported  the provider returned usage.output_tokens_details.thinking_tokens
  counted   the bench tokenized the full thinking text an oMLX server returned
  unavailable

A budget hit is "yes" when the observer saw the server force the end of thinking, "inferred" when a
reported or counted number reaches the budget, "no", "unknown" or "no_budget".
"""
import json
from urllib.request import Request, urlopen

# A forced close and re-tokenized text can differ from the server's own count by a few tokens.
MARGIN = 16
# Strongest first: how one attempt's requests combine.
HITS = ("yes", "inferred", "unknown", "no", "no_budget")


def count(endpoint, text, timeout=60):
    """Tokens in `text` according to the server's tokenizer, or None if it cannot say."""
    body = json.dumps({"model": endpoint.model, "prompt": text, "add_special_tokens": False}).encode()
    request = Request(endpoint.url + "/v1/tokenize", data=body,
                      headers={"Content-Type": "application/json", **endpoint.headers()})
    try:
        with urlopen(request, timeout=timeout) as response:
            return int(json.load(response)["count"])
    except (OSError, KeyError, ValueError, TypeError):
        return None


def measure(endpoint, budget, text, usage, events=()):
    """Describe one request. `text` is its returned thinking, `events` the observer's events for it."""
    closed = [e for e in events if e.get("event") == "thinking_closed"]
    forced = any(e.get("event") == "thinking_limit" for e in events)
    reported = ((usage or {}).get("output_tokens_details") or {}).get("thinking_tokens")
    tokens, source = None, "unavailable"
    if closed:
        tokens, source = sum(e["thinking_positions"] for e in closed), "observed"
    elif reported is not None:
        tokens, source = reported, "reported"
    elif getattr(endpoint, "full_thinking", False):
        # Only servers known to return the model's whole reasoning; a summary would undercount.
        tokens = count(endpoint, text) if text else 0
        if tokens is not None:
            source = "counted"
    if budget is None:
        hit = "no_budget"
    elif forced:
        hit = "yes"
    elif source == "observed":
        hit = "no"
    elif tokens is None:
        hit = "unknown"
    else:
        hit = "inferred" if tokens >= budget - MARGIN else "no"
    return {"tokens": tokens, "source": source, "budget_hit": hit}


def summarize(requests, budget):
    """One attempt's totals from its per-request measurements."""
    tokens = [r["tokens"] for r in requests]
    sources = sorted({r["source"] for r in requests})
    states = {r["budget_hit"] for r in requests}
    state = next((h for h in HITS if h in states), "no_budget" if budget is None else "unknown")
    hits = sum(r["budget_hit"] in ("yes", "inferred") for r in requests)
    return {
        "thinking_tokens": None if not tokens or None in tokens else sum(tokens),
        "thinking_source": "+".join(sources) or "unavailable",
        "budget_hit": state,
        # None means the number of hits is not known, which is different from zero.
        "thinking_limit_hits": None if state == "unknown" and not hits else hits,
    }
