class RestartBudget:
    def __init__(self,max_attempts=3,stable_seconds=60):self.maximum=max_attempts;self.stable=stable_seconds;self.reset()
    def reset(self):self.attempts=0;self.last_healthy=None
    def healthy(self,now):self.last_healthy=now
    def consume(self,now):
        if self.last_healthy is not None and now-self.last_healthy>=self.stable:self.attempts=0
        if self.attempts>=self.maximum:return None
        self.attempts+=1;return self.attempts
