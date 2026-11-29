def rollback_status(measurement):
    return "ROLLED_BACK" if measurement.get("requests",0)>0 and measurement.get("correct_responses")==measurement["requests"] and measurement.get("server_errors")==0 else "ESCALATED"
