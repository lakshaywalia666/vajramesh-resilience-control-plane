# ADR-0014: Serve a read-only operator console from the control plane

## Status

Accepted

## Context

The local lab has verified incident, topology, evaluation, audit, and runbook
retrieval APIs, but an operator must combine several JSON responses to inspect
the working system. A separate frontend service would add another image,
dependency toolchain, deployment, network-policy path, and resource request
before the interaction contract is stable.

## Decision

1. Serve one dependency-free operator console from the control-plane root path.
2. Read only the existing same-origin APIs plus a bounded system-summary API.
   The console does not expose approval, remediation, Git, shell, or Kubernetes
   mutations.
3. Render API values using DOM text nodes rather than HTML injection.
4. Apply `no-store`, deny framing and referrers, and restrict content with a
   default-deny Content Security Policy. Permit only inline packaged script and
   style plus same-origin API connections.
5. Keep the service private as a Kubernetes `ClusterIP`. Operators open it
   through the authenticated kubeconfig and a temporary local port-forward.
6. Reuse the existing control-plane image, resource limits, signed build path,
   and manual Argo CD synchronization process.

## Consequences

- The running system becomes directly inspectable without a new service or
  cloud resource.
- The console remains an observation surface; policy-gated changes continue
  through the existing API and reviewed GitOps workflow.
- A later developer portal can replace this page without changing the domain
  or API contracts.
