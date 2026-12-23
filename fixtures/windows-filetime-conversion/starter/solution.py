def unix_time(low,high):
    value=(high<<32)|low
    seconds=value/10_000_000-11_644_473_600
    whole=int(seconds)
    return whole,int((seconds-whole)*1_000_000_000)
