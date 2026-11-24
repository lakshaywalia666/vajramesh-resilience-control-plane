# ADR-0007: Lightweight GitOps and fail-closed policy enforcement

- Status: Accepted
- Date: 2026-08-06

## Context

The gateway has 16 GiB RAM and must host the working control plane without turning the M2 safety boundary into a large platform installation. Remediation decisions must be independently inspectable, application changes must be validated by Kubernetes, and no controller may auto-apply a proposed rollback before human approval.

## Decision

- Package the control plane and its policy service as a Helm chart.
- Run Open Policy Agent as a small, digest-pinned service in `vajramesh-system`.
- Configure the control plane to deny remediation whenever OPA is unavailable or returns an invalid decision.
- Install Argo CD Core `v3.4.2`, which omits the API server, UI, and SSO components.
- Restrict the Argo CD project to this repository, the in-cluster API, and `vajramesh-system`.
- Keep application synchronization manual. Approval remains a separate, audited action before Git changes are merged or synchronized.
- Run `helm lint`, render the chart, and submit it to the live Kubernetes API with `--dry-run=server` before publication.

## Consequences

Policy failures stop changes instead of silently falling back. Git and Kubernetes validation become real enforcement layers. The gateway gains a small always-on controller footprint, and private-repository access requires a read-only deploy key stored outside Git and inside a Kubernetes Secret.
