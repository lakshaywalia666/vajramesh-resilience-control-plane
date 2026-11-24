variable "project_id" {
  description = "GCP project that owns billing and the disposable node."
  type        = string
}

variable "region" {
  type    = string
  default = "asia-south1"
}

variable "zone" {
  type    = string
  default = "asia-south1-a"
}

variable "machine_type" {
  description = "Compute Engine machine type. Verify Free Tier eligibility before applying."
  type        = string
  default     = "e2-small"
}

variable "ssh_user" {
  type    = string
  default = "vajramesh"
  validation {
    condition     = can(regex("^[a-z_][a-z0-9_-]{0,31}$", var.ssh_user))
    error_message = "ssh_user must be a safe Linux account name."
  }
}

variable "ssh_public_key" {
  description = "OpenSSH public key. Never place a private key in Terraform variables."
  type        = string
  sensitive   = true
  validation {
    condition     = can(regex("^(ssh-(rsa|ed25519)|ecdsa-sha2-nistp[0-9]+) ", trimspace(var.ssh_public_key)))
    error_message = "ssh_public_key must be a valid OpenSSH public key."
  }
}

variable "allowed_ssh_cidr" {
  description = "Single trusted operator CIDR allowed to SSH."
  type        = string
  validation {
    condition     = can(cidrhost(var.allowed_ssh_cidr, 0)) && !contains(["0.0.0.0/0", "::/0"], var.allowed_ssh_cidr)
    error_message = "Use a valid, restricted operator CIDR; internet-wide SSH is prohibited."
  }
}

variable "owner" {
  type    = string
  default = "lakshay-walia"
}

variable "environment" {
  type    = string
  default = "experiment"
}

variable "expires_at" {
  type = string
  validation {
    condition     = can(regex("^[0-9]{4}-[0-9]{2}-[0-9]{2}$", var.expires_at))
    error_message = "expires_at must use YYYY-MM-DD."
  }
}

variable "confirm_costs" {
  description = "Explicit acknowledgement that cloud resources may incur charges."
  type        = bool
  default     = false
}

variable "k3s_version" {
  type    = string
  default = "v1.36.2+k3s1"
}
