import json
class Status:
    def __init__(self):self.running=False;self.model=None;self.bench=None
    def apply(self,payload):
        try:
            d=json.loads(payload)
            if type(d['running']) is not bool or not isinstance(d['current_model'],str) or not isinstance(d['current_bench_id'],str):return False
            self.running=d['running'];self.model=d['current_model'];self.bench=d['current_bench_id'];return True
        except (ValueError,KeyError,TypeError):return False
