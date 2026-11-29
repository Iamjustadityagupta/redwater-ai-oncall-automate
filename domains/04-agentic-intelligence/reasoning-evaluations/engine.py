def score(expected, predicted):
    expected=set(expected); predicted=set(predicted); hits=len(expected&predicted)
    return {"precision":hits/len(predicted) if predicted else 0,"recall":hits/len(expected) if expected else 0}
