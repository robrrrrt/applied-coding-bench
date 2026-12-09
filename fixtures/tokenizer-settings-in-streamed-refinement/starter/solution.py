def refine(model,text,trust_remote_code,factory,stream=False):
    tokenizer=factory(model,trust_remote_code=trust_remote_code if not stream else False)
    tokens=tokenizer.encode(text)
    normalized=tokenizer.decode(tokens)
    return iter(normalized) if stream else normalized
