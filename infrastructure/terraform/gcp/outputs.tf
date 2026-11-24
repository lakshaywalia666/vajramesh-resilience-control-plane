output "public_ip" {
  description = "Temporary public IPv4 address. Destroy the stack when the experiment ends."
  value       = google_compute_instance.node.network_interface[0].access_config[0].nat_ip
}

output "private_ip" {
  value = google_compute_instance.node.network_interface[0].network_ip
}

output "ssh_command" {
  value = "ssh ${var.ssh_user}@${google_compute_instance.node.network_interface[0].access_config[0].nat_ip}"
}

output "k3s_status_command" {
  value = "ssh ${var.ssh_user}@${google_compute_instance.node.network_interface[0].access_config[0].nat_ip} sudo systemctl status k3s"
}
