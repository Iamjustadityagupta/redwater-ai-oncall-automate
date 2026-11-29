def candidate_slot(index, every=5):
    if index<0 or every<2: raise ValueError("invalid traffic allocation")
    return index%every==0
