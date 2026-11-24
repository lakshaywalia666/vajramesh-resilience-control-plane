# ADR-0002: Lightweight single-node K3s gateway foundation

- Status: accepted
- Date: 2026-08-05

## Context

The gateway has 8 logical CPU threads, 15.2 GiB usable memory, an SSD, and a static LAN address. VajraMesh needs a continuously available management cluster, but its resource plan does not permit every future datastore and security tool to run continuously.

## Decision

- Pin K3s `v1.36.2+k3s1` and verify the official release checksum before installation.
- Use embedded SQLite and Flannel for the first single-node management cluster.
- Enable Kubernetes secret encryption at rest.
- Disable bundled Traefik and ServiceLB until ingress and LAN exposure are designed explicitly.
- Disable swap on the control-plane node, while retaining a restorable `fstab` backup.
- Separate the trusted control plane (`vajramesh-system`) from the attack lab (`vajrarange`).
- Enforce namespace quotas, default container limits, Pod Security labels, and default-deny network policy immediately.
- Keep kubeconfig, SSH keys, and passwords outside the repository with user-only local ACLs.
- Load development images directly into the one-node containerd store until a signed registry workflow exists.

## Consequences

- The base cluster remains small enough for the gateway.
- A single-node/SQLite cluster is not highly available; backups and a second logical cluster come later.
- Flannel is an intentional temporary baseline. Cilium/Hubble adoption requires a planned migration and measurements.
- Direct image loading is local-development plumbing, not the final supply-chain design.
