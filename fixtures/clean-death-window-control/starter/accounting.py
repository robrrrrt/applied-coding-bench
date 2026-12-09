class Accounting:
    def __init__(self, bodies):
        self.bodies = dict(bodies)
        self.observed = {pair: [] for pair in bodies}
        self.pending = set()
        self.total_deaths = 0
        self.window_start = 0
        self.closing = False

    def begin_window(self):
        self.window_start = self.total_deaths

    def observe_death(self, body):
        if self.closing:
            return
        for pair, owned_body in self.bodies.items():
            self.observed[pair].append(body)
            if body != owned_body or body in self.pending:
                continue
            self.pending.add(body)
            self.total_deaths += 1

    def replace(self, pair, body):
        self.pending.discard(self.bodies[pair])
        self.bodies[pair] = body

    def report(self):
        return {"total": self.total_deaths, "window": self.total_deaths - self.window_start}
