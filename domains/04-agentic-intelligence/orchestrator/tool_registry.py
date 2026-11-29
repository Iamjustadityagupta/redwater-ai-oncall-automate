class ReadOnlyTools:
    def __init__(self, tools): self._tools=dict(tools)
    def invoke(self, name, **args):
        if name not in self._tools: raise PermissionError("Tool not allowed")
        return self._tools[name](**args)
