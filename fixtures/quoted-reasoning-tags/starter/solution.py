import re
class Parser:
    def __init__(self): self.parts = []
    def feed(self, chunk): self.parts.append(chunk)
    def finish(self):
        text = ''.join(self.parts)
        reasoning = ''.join(re.findall(r'<think>(.*?)</think>', text, re.S))
        return reasoning, re.sub(r'<think>.*?</think>', '', text, flags=re.S)
