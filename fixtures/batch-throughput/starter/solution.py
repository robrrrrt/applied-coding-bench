def generation_rate(requests):
    if not requests:return 0.0
    start=max(r['first'] for r in requests);end=max(r['end'] for r in requests)
    return sum(r['timeline'][-1][1] if r['timeline'] else 0 for r in requests)/max(end-start,1e-9)
