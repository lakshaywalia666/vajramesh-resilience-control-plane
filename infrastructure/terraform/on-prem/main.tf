locals {
  cloud_init = templatefile("${path.module}/../templates/k3s-cloud-init.yaml.tftpl", {
    node_name   = var.node_name
    k3s_version = var.k3s_version
  })
}

resource "terraform_data" "existing_host_contract" {
  input = {
    host_address = var.host_address
    ssh_user     = var.ssh_user
    node_name    = var.node_name
    k3s_version  = var.k3s_version
  }

  lifecycle {
    precondition {
      condition     = var.confirm_existing_host
      error_message = "Set confirm_existing_host=true only for a dedicated or explicitly approved Ubuntu host."
    }
  }
}
