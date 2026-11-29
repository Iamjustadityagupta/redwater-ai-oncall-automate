package aegis.repair
import rego.v1
test_denies_prod if { not allow with input as {"environment":"production"} }
test_denies_empty if { not allow with input as {} }
