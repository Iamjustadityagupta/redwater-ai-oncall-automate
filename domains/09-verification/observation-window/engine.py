def adequate(count,seconds,min_count=30,min_seconds=1):
    return type(count) is int and count>=min_count and type(seconds) in (float,int) and seconds>=min_seconds
