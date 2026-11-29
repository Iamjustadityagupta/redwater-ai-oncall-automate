def burn_rate(errors, requests, objective=.999):
    if not 0<objective<1 or not 0<=errors<=requests: raise ValueError("invalid SLO inputs")
    return errors/requests/(1-objective) if requests else None

def alert_windows(windows, threshold=.2, minimum=10):
    return len(windows)>=2 and all(w["requests"]>=minimum and w["error_rate"] is not None and w["error_rate"]>=threshold for w in windows[-2:])
