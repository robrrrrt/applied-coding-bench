class RenameIndex:
    def __init__(self,initial):self.files=dict(initial);self.pending=None
    def feed(self,events):
        for kind,cookie,path,identity in events:
            if kind=='from':self.pending=self.files.pop(path,None)
            else:
                self.files[path]=self.pending if self.pending is not None else identity
                self.pending=None
    def flush(self):self.pending=None
