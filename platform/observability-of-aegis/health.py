def status(state): return {"busy":bool(state.get("busy")),"error":bool(state.get("error")),"scope":"local"}
