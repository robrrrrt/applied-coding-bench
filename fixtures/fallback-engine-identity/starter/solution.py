class Unavailable(Exception): pass
def complete(requested, aliases, engines, fallback, prompt):
    resolved=aliases.get(requested,requested)
    try: text,tokens=engines[resolved].generate(prompt)
    except Unavailable: text,tokens=engines[fallback].generate(prompt)
    return {'body':{'model':requested,'text':text,'tokens':tokens},'headers':{},'accounting':{'engine':resolved,'tokens':tokens}}
