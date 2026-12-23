def delays(attempts, base=1, history=[]):
    # TODO: the shared default list grows across calls, and the last delay is not capped.
    for attempt in range(attempts):
        history.append(base * 2 ** attempt)
    return history
