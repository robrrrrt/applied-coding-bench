class Accounting:
    def __init__(self):
        self.frame = None
        self.planner_wall = 0
        self.before = 0
        self.current_pair = None
        self.next_query = 0
        self.pending = {}
        self.records = []
        self.frame_planner = {}

    def begin_frame(self, frame):
        self.frame = frame
        self.before = self.planner_wall

    def select_pair(self, pair):
        self.current_pair = pair

    def planner_work(self, milliseconds):
        self.planner_wall += milliseconds

    def begin_query(self, tile):
        token = self.next_query
        self.next_query += 1
        self.pending[token] = (self.frame, self.current_pair, tile)
        return token

    def end_query(self, token, hits):
        frame, pair, tile = self.pending.pop(token)
        row = {"frame": frame, "pair": pair, "tile": tile, "hits": hits}
        self.records.append(row)
        return row

    def end_frame(self):
        value = self.planner_wall - self.before
        self.frame_planner[self.frame] = value
        return value
