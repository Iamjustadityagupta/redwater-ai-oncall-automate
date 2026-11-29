class Capabilities:
    def __init__(self,readers): self.readers=dict(readers)
    def call(self,name,**args):
        if name not in self.readers: raise PermissionError("No registered read capability")
        return self.readers[name](**args)
