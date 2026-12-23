def merge(intervals):
    result = []
    for start, end in intervals:
        result.append((start, end))
    return result
