locals {
  name = "vajramesh-${var.environment}"
  labels = {
    project     = "vajramesh"
    owner       = replace(lower(var.owner), "_", "-")
    environment = replace(lower(var.environment), "_", "-")
    expires_at  = replace(var.expires_at, "-", "_")
    cost_center = "personal-lab"
    managed_by  = "terraform"
  }
}

resource "google_project_service" "compute" {
  project            = var.project_id
  service            = "compute.googleapis.com"
  disable_on_destroy = false
}

resource "google_compute_network" "this" {
  name                    = local.name
  auto_create_subnetworks = false
  depends_on              = [google_project_service.compute]
}

resource "google_compute_subnetwork" "this" {
  name          = local.name
  ip_cidr_range = "10.43.10.0/24"
  region        = var.region
  network       = google_compute_network.this.id
}

resource "google_compute_firewall" "ssh" {
  name      = "${local.name}-ssh"
  network   = google_compute_network.this.name
  direction = "INGRESS"
  priority  = 1000

  source_ranges = [var.allowed_ssh_cidr]
  target_tags   = ["vajramesh-node"]

  allow {
    protocol = "tcp"
    ports    = ["22"]
  }
}

resource "google_compute_instance" "node" {
  name         = local.name
  machine_type = var.machine_type
  zone         = var.zone
  tags         = ["vajramesh-node"]
  labels       = local.labels

  boot_disk {
    initialize_params {
      image = "projects/ubuntu-os-cloud/global/images/family/ubuntu-2404-lts-amd64"
      size  = 24
      type  = "pd-balanced"
    }
  }

  network_interface {
    subnetwork = google_compute_subnetwork.this.id
    access_config {}
  }

  metadata = {
    block-project-ssh-keys = "TRUE"
    ssh-keys               = "${var.ssh_user}:${trimspace(var.ssh_public_key)}"
    user-data = templatefile("${path.module}/../templates/k3s-cloud-init.yaml.tftpl", {
      node_name   = local.name
      k3s_version = var.k3s_version
    })
  }

  shielded_instance_config {
    enable_secure_boot          = true
    enable_vtpm                 = true
    enable_integrity_monitoring = true
  }

  lifecycle {
    precondition {
      condition     = var.confirm_costs
      error_message = "Set confirm_costs=true only after reviewing the plan, account eligibility, and budget."
    }
  }

  depends_on = [google_project_service.compute]
}
