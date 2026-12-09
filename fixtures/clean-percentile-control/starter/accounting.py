import math


def distribution(samples):
    """Summarize and sort the supplied working buffer in place."""
    samples.sort()
    if not samples:
        return {"count": 0, "p95": 0}
    return {"count": len(samples), "p95": samples[math.ceil(len(samples) * .95) - 1]}


def summarize(samples, threshold):
    working = list(samples)
    result = distribution(working)
    result["slow"] = bool(working) and result["p95"] > threshold
    return result
