# VajraMesh portable infrastructure

This directory provides four isolated Terraform roots for a small, single-node K3s target. It intentionally does **not** deploy managed Kubernetes, expose the Kubernetes API, store cloud credentials, or run remote-exec provisioners.

| Target | Root | What Terraform manages |
|---|---|---|
| AWS | `aws/` | VPC, restricted SSH security group, key pair, encrypted EC2 node |
| GCP | `gcp/` | VPC, restricted SSH firewall, Shielded Compute Engine node |
| Azure | `azure/` | Resource group, VNet, NSG, public IP, secure Linux VM |
| On-prem | `on-prem/` | Validated contract and rendered cloud-init for an existing Ubuntu host |

All cloud roots create one temporary Ubuntu 24.04 VM and install pinned K3s using a downloaded SHA-256 checksum. They default to `confirm_costs = false`; a plan/apply cannot create the VM until the operator explicitly opts in. Public IPv4 addresses, disks, network traffic, and VM time can be billable even when an account is Free Tier eligible.

## Prerequisites

- Terraform 1.6+ or a compatible OpenTofu version
- a new SSH key pair; pass only the `.pub` value
- provider-native authentication (`aws configure`, `gcloud auth application-default login`, or `az login`)
- a `/32` operator public IP CIDR; `0.0.0.0/0` and `::/0` are rejected
- a real cleanup date and an approved budget

Do not put access keys, private SSH keys, passwords, kubeconfigs, or real secrets in `.tfvars` files. State can contain sensitive infrastructure data: for shared use, add an encrypted remote backend with locking before deployment.

## Safe workflow

Run each command inside exactly one provider root:

```bash
cd infrastructure/terraform/aws       # or gcp, azure, on-prem
cp terraform.tfvars.example terraform.tfvars
# Edit terraform.tfvars. Keep confirm_costs=false for init/validate.
terraform init
terraform fmt -check
terraform validate
# Before planning, set confirm_costs=true (or confirm_existing_host=true on-prem).
# This acknowledges the selected target; it does not create anything by itself.
terraform plan -out vajramesh.tfplan
```

For a cloud experiment, review the complete plan and current provider pricing/free-tier terms. Only then set `confirm_costs = true`, make a fresh saved plan, and apply that exact plan:

```bash
terraform plan -out vajramesh.tfplan
terraform apply vajramesh.tfplan
```

After cloud-init finishes, check the node using the `k3s_status_command` output. Deploy the application with `scripts/deploy-target.ps1` or `scripts/deploy-target.sh`.

Destroy the same day and verify the plan removes every object:

```bash
terraform plan -destroy -out destroy.tfplan
terraform apply destroy.tfplan
```

The repository ignores `.terraform/`, state, saved plans matching `*.tfplan` when configured locally, crash logs, and real `.tfvars`. Never commit them.

## Security boundary

The generated hosts accept SSH only from the supplied operator CIDR. Password login and root login are disabled. Port 6443 is not exposed. Application access should use an SSH tunnel, VPN, or a separately reviewed private ingress design.

Terraform prepares compute and K3s; the deployment scripts transfer a locally built application image and apply the portable control-plane Helm release. The full gateway observability/security profile remains separate because Falco, SPIRE, storage, load balancers, and kernel capabilities require environment-specific review.
