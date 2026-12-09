from dataclasses import dataclass,field
@dataclass
class Output:
    request: str
    delta_text: str=''
    delta_ids: list=field(default_factory=list)
    text: str=''
    tokens: int=0
    finished: bool=False
    cached: int=0
    first_token_at: float=0.0
    benchmark_trace: list=field(default_factory=list)
    benchmark_width: int=0
    finish_reason: str=''
def merge(old,new):
    return Output(new.request,old.delta_text+new.delta_text,old.delta_ids+new.delta_ids,new.text,new.tokens,new.finished,new.cached)
