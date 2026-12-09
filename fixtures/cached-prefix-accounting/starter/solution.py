def admit(current,estimated_new,hot_bytes,cached_tokens,bytes_per_token,limit):
    credit=max(0,hot_bytes-estimated_new)
    projected=max(0,current+estimated_new-credit)
    return {'credit':credit,'projected':projected,'allowed':projected<=limit}
