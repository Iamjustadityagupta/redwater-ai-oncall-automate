from oncall.proof import verify_proof

def report(folder):
    proof=verify_proof(folder)
    return {"integrity":proof,"certification":False,"scope":"local demo evidence only"}
