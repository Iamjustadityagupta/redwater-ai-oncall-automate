package aegis.repair
import rego.v1
default allow := false
allow if {
  input.environment == "local-staging"
  input.target == "app.py"
  input.policy_approved == true
  input.candidate_sha256 == input.approved_sha256
  regex.match("^[a-f0-9]{64}$", input.candidate_sha256)
  input.protected_tests_passed == true
  input.kill_switch == false
}
