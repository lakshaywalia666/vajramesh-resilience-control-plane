output "target" {
  value = terraform_data.existing_host_contract.output
}

output "rendered_cloud_init" {
  description = "Sensitive because operators may extend cloud-init locally. Save it explicitly when needed."
  value       = local.cloud_init
  sensitive   = true
}

output "render_cloud_init_command" {
  value = "terraform output -raw rendered_cloud_init > cloud-init.yaml"
}

output "ssh_command" {
  value = "ssh ${var.ssh_user}@${var.host_address}"
}

output "instruction" {
  value = "This root records and validates an existing host contract only; it never opens SSH or executes a provisioner. Apply cloud-init during OS installation, then use scripts/deploy-target.*."
}
