def select(records, max_chars=100000):
    result=[]; used=0
    for r in records:
        length=len(r["text"])
        if used+length<=max_chars: result.append(r); used+=length
    return result
