def reconcile(expected,actual):
    return {"state":"MATCH" if expected==actual else "DRIFT","expected":expected,"actual":actual,"automatic_write":False}
