output "public_ip" {
  description = "Temporary public IPv4 address. Destroy the stack when the experiment ends."
  value       = aws_instance.node.public_ip
}

output "private_ip" {
  value = aws_instance.node.private_ip
}

output "ssh_command" {
  value = "ssh ubuntu@${aws_instance.node.public_ip}"
}

output "k3s_status_command" {
  value = "ssh ubuntu@${aws_instance.node.public_ip} sudo systemctl status k3s"
}
