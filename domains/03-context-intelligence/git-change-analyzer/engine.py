import difflib

def diff(before, after, path="app.py"):
    return "".join(difflib.unified_diff(before.splitlines(True),after.splitlines(True),fromfile="a/"+path,tofile="b/"+path))
