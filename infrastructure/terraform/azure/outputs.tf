output "public_ip" {
  description = "Temporary public IPv4 address. Destroy the stack when the experiment ends."
  value       = azurerm_public_ip.node.ip_address
}

output "private_ip" {
  value = azurerm_network_interface.node.private_ip_address
}

output "ssh_command" {
  value = "ssh ${var.admin_username}@${azurerm_public_ip.node.ip_address}"
}

output "k3s_status_command" {
  value = "ssh ${var.admin_username}@${azurerm_public_ip.node.ip_address} sudo systemctl status k3s"
}
