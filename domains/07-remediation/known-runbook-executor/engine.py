def patch_fixture(source, old, new):
    if source.count(old)!=1: raise ValueError("Expected exact fixture source span")
    return source.replace(old,new,1)
