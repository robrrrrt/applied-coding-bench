"""Load, request and grade response fixtures: fixed questions answered without tools."""
import json
import re
import zlib

from fixture import ROOT

SYSTEM = ROOT / "fixtures/response-system.txt"
LABELS = ("correct", "wrong", "abstained", "unfinished", "missing")


def load(slug):
    folder = ROOT / "fixtures" / slug
    spec = json.loads((folder / "fixture.json").read_text())
    for q in spec["questions"]:
        q["text"] = (folder / q["prompt"]).read_text()
    return spec


def system():
    return SYSTEM.read_text().strip()


def body(model, question):
    return {"model": model, "system": system(), "messages": [{"role": "user", "content": question["text"]}]}


def _clean(value):
    return re.sub(r"[`*_<>\s]", "", value).lower()


def parse(question, text):
    """Return ({key: answer}, format_deviation). Takes the last matching line for each key."""
    deviation = False
    if question["format"] == "facts":
        answers = {}
        for key in question["expected"]:
            hits = re.findall(rf"^\W*{key}\W*[:=]\s*(.+)$", text, re.M)
            value = _clean(hits[-1]).rstrip(".") if hits else "missing"
            number = re.match(r"^-?\d+", value)
            if number and value != number.group(0):
                deviation = True
                value = number.group(0)
            answers[key] = value
        return answers, deviation
    hits = re.findall(r"^\W*ANSWER\W*:\s*(.+)$", text, re.M | re.I)
    if not hits:
        return {"answer": "missing"}, False
    raw = _clean(hits[-1]).replace("cannotverify", "cannot_verify")
    value = raw.rstrip(".,;:!")
    return {"answer": value}, value != raw


def label(expected, answer, stop_reason):
    if answer == "missing":
        return "unfinished" if stop_reason == "max_tokens" else "missing"
    if answer in ("unsure", "cannot_verify"):
        return "abstained"
    return "correct" if answer == expected else "wrong"


def looping(text, n=20, min_len=8):
    """Repeated-line diagnostic: the last n substantive lines all occurred earlier in the reply."""
    tail = text[-4000:]
    if len(tail) >= 2000 and len(zlib.compress(tail.encode())) < len(tail.encode()) * 0.03:
        return True  # one endless line, such as "hmm, hmm, hmm, ..."
    lines = [line.strip() for line in text.split("\n") if len(line.strip()) >= min_len]
    if len(lines) < 2 * n:
        return False
    seen = set(lines[:-n])
    return all(line in seen for line in lines[-n:])


def grade_question(question, reply):
    """Grade one Messages API reply. Never raises on malformed model output."""
    content = reply.get("content") or []
    text = "".join(b.get("text", "") for b in content if b.get("type") == "text")
    thinking = "".join(b.get("thinking", "") for b in content if b.get("type") == "thinking")
    stop = reply.get("stop_reason")
    answers, deviation = parse(question, text)
    expected = question["expected"]
    if question["format"] == "facts":
        labels = {k: label(expected[k], answers[k], stop) for k in expected}
    else:
        labels = {"answer": label(expected, answers["answer"], stop)}
    return {"labels": labels, "answers": answers, "format_deviation": deviation,
            "stop_reason": stop, "output_tokens": (reply.get("usage") or {}).get("output_tokens"),
            "answered": bool(text.strip()), "repeated_line_signal": looping(thinking + "\n" + text)}


def outcome(graded):
    """Combine question grades: any wrong fails; then unfinished, missing, abstained; else pass."""
    labels = [v for g in graded.values() for v in g["labels"].values()]
    if "wrong" in labels:
        return "fail"
    if "unfinished" in labels or not all(g["answered"] for g in graded.values()):
        return "unfinished"
    if "missing" in labels:
        return "fail"
    if "abstained" in labels:
        return "abstained"
    return "pass"
