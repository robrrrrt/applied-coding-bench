"""Verify an unscored forced thinking-to-answer transition on the active runtime."""
import json
import time
from urllib.request import Request, urlopen
from fixture import write_json


def events(audit_dir):
    """Observer events so far; a line another request is still writing is ignored."""
    path = audit_dir / "events.jsonl"
    found = []
    for line in path.read_text().splitlines() if path.exists() else []:
        try:
            found.append(json.loads(line))
        except ValueError:
            continue
    return found


def request(endpoint, body, timeout=14400):
    start = time.monotonic()
    req = Request(endpoint.url + "/v1/messages", data=json.dumps(body).encode(),
                  headers={"Content-Type": "application/json", "Authorization": "Bearer " + endpoint.key,
                           "anthropic-version": "2023-06-01"})
    with urlopen(req, timeout=timeout) as response:
        result = json.load(response)
        request_id = response.headers.get("x-omlx-request-id")
    return {"response": result, "audit": [e for e in events(endpoint.audit_dir) if request_id and e.get("request") == request_id],
            "seconds": time.monotonic()-start, "request_id": request_id}


def verify(endpoint, folder):
    body = {"model": endpoint.model, "max_tokens": 256,
            "thinking": {"type": "adaptive", "budget_tokens": 16}, "output_config": {"effort": "high"},
            "temperature": .6, "top_p": .95, "top_k": 20,
            "messages": [{"role": "user", "content": "Solve SEND + MORE = MONEY with distinct digits and no leading zeros. Return one valid assignment."}]}
    data = request(endpoint, body, timeout=180)
    response = data["response"]
    events = data["audit"]
    data["qualified"] = (any(e["event"] == "thinking_limit" and e["budget"] == 16 for e in events)
                         and any(e["event"] == "thinking_closed" and e["forced"] for e in events)
                         and any(b.get("type") == "text" and b.get("text", "").strip() for b in response.get("content", [])))
    data["request"] = body
    write_json(folder / "budget-check.json", data)
    if not data["qualified"]:
        raise ValueError("Thinking-to-answer budget transition did not qualify; inspect budget-check.json")
    return data
