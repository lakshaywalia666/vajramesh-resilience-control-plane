variable "host_address" {
  description = "IP address or DNS name of an existing Ubuntu 24.04 host."
  type        = string
  validation {
    condition     = length(trimspace(var.host_address)) > 0 && !can(regex("[[:space:];|&]", var.host_address))
    error_message = "host_address must be a non-empty IP address or DNS name without shell metacharacters."
  }
}

variable "ssh_user" {
  type    = string
  default = "ubuntu"
  validation {
    condition     = can(regex("^[a-z_][a-z0-9_-]{0,31}$", var.ssh_user))
    error_message = "ssh_user must be a safe Linux account name."
  }
}

variable "node_name" {
  type    = string
  default = "vajramesh-on-prem"
  validation {
    condition     = can(regex("^[a-z0-9][a-z0-9-]{0,62}$", var.node_name))
    error_message = "node_name must be a valid lowercase DNS label."
  }
}

variable "k3s_version" {
  type    = string
  default = "v1.36.2+k3s1"
}

variable "confirm_existing_host" {
  description = "Confirms this is a dedicated/approved host. Terraform performs no remote action."
  type        = bool
  default     = false
}
