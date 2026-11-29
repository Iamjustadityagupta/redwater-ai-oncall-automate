terraform {
  required_version = ">= 1.5"
}
variable "environment" {
  type = string
  default = "local-staging"
  validation {
    condition = var.environment == "local-staging"
    error_message = "Production provisioning is intentionally disabled."
  }
}
output "deployment_scope" {
  value = var.environment
}
# No cloud resources are provisioned by this reference guard.
