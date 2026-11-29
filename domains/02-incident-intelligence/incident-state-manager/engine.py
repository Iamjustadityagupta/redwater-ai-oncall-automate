TERMINAL={"RESOLVED","ROLLED_BACK","INCONCLUSIVE","ESCALATED"}
def transition(current, target):
    if current in TERMINAL or current!="RUNNING" or target not in TERMINAL: raise ValueError("invalid incident transition")
    return target
