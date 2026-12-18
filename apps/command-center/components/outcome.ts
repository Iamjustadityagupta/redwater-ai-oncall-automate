import type { Incident } from "../app/types";

// The API can publish RESOLVED while it is still sealing the evidence.
export function recoveryVerified(incident: Incident | null) {
  return incident?.status === "RESOLVED" &&
    incident.after_tests?.passed === true &&
    incident.replay?.passed === true &&
    (incident.replay.requests ?? 0) > 0 &&
    incident.reference_proof?.passed === true &&
    incident.recovery_proof?.decision === "PASS" &&
    incident.recovery_proof.passed === true &&
    incident.proof_integrity?.valid === true &&
    incident.proof_recomputed?.valid === true &&
    incident.proof_recomputed.decision === "PASS";
}

export function outcome(incident: Incident | null, busy = false) {
  if (busy) return incident?.status === "RESOLVED" ? "Verifying" : "Investigating";
  if (!incident) return "Idle";
  if (recoveryVerified(incident)) return "Recovered";
  if (incident.proof_integrity?.valid === false) return "Unverified";
  switch (incident.status) {
    case "RESOLVED": return "Unverified";
    case "ESCALATED": return "Blocked";
    case "ROLLED_BACK": return "Rolled back";
    case "INCONCLUSIVE": return "Inconclusive";
    case "RUNNING": return "Investigating";
    default: return incident.status;
  }
}
