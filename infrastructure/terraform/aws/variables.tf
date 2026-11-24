variable "region" {
  description = "AWS region for the disposable VajraMesh node."
  type        = string
  default     = "ap-south-1"
}

variable "instance_type" {
  description = "EC2 instance type. Verify Free Tier eligibility in your account before applying."
  type        = string
  default     = "t3.small"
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
  description = "Single trusted operator CIDR allowed to SSH, for example 203.0.113.10/32."
  type        = string

  validation {
    condition     = can(cidrhost(var.allowed_ssh_cidr, 0)) && !contains(["0.0.0.0/0", "::/0"], var.allowed_ssh_cidr)
    error_message = "Use a valid, restricted operator CIDR; internet-wide SSH is prohibited."
  }
}

variable "owner" {
  description = "Human owner tag."
  type        = string
  default     = "lakshay-walia"
}

variable "environment" {
  description = "Environment tag."
  type        = string
  default     = "experiment"
}

variable "expires_at" {
  description = "Required cleanup date in YYYY-MM-DD format."
  type        = string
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
  description = "Pinned K3s release installed after checksum verification."
  type        = string
  default     = "v1.36.2+k3s1"
}
