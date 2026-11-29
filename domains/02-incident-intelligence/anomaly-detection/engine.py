from statistics import median

def robust_anomaly(history, value, threshold=6):
    if len(history)<10: return {"state":"INSUFFICIENT"}
    center=median(history); mad=median(abs(x-center) for x in history)
    if mad==0: return {"state":"ANOMALY" if value!=center else "NORMAL","median":center,"mad":mad}
    score=.6745*abs(value-center)/mad
    return {"state":"ANOMALY" if score>=threshold else "NORMAL","score":score}
