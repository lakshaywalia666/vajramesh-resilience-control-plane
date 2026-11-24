# ADR-0008: Verify workload identity before accepting runtime attribution

- Status: Accepted
- Date: 2026-08-06

## Context

M3 needs runtime evidence that can affect root-cause ranking without trusting labels supplied by an alert producer. Falco can identify a pod and its UID, but a SPIFFE ID inferred from those unverified fields would only look authoritative. The gateway also has a fixed 16 GiB memory budget, so a broad security platform is not appropriate.

## Decision

Deploy the hardened SPIRE Helm charts and Falco chart at pinned chart versions with every rendered runtime image pinned by digest. SPIRE issues the standard identity `spiffe://vajramesh.local/ns/<namespace>/sa/<service-account>` only in namespaces labeled `spiffe.io/identity=enabled`.

The payment service mounts the SPIFFE CSI volume and exposes only its verified SPIFFE ID at `/identity`. It never returns an SVID certificate or private key, and it fails closed if the Workload API is unavailable or the SVID differs from the configured identity.

Falco evaluates one custom rule: reads beneath `/var/run/vajrarange/decoy/` in the isolated `vajrarange` namespace. The target file contains no real credential. Falco posts JSON to a dependency-free adapter with a read-only Kubernetes token. The adapter accepts only the named rule and namespace, fetches the pod, verifies its immutable UID, derives the SPIFFE ID from the actual service account, and then emits the canonical `security.secret_access` event. Duplicate alerts produce the same deterministic event ID.

The ranker adds a bounded 0.05 attribution bonus only when `workload_identity` is present, `attributes.identity_verified` is exactly `true`, and `attributes.identity_verifier` identifies the Kubernetes API verification path. Identity cannot replace signal specificity; it only strengthens attribution.

## Consequences

- Runtime evidence is traceable to an immutable pod UID and Kubernetes service account.
- The adapter token can only `get` pods in `vajrarange`.
- SPIRE agent/CSI and Falco require elevated host access, so their dedicated namespaces use the privileged Pod Security profile. Application namespaces remain restricted or baseline.
- Falco's egress and the adapter's Kubernetes API egress are visible exceptions to the default-deny application boundary. K3s enforces the API rule after Service DNAT, so it is restricted to the gateway's static `192.168.1.18/32` address on TCP 6443.
- The always-on request is approximately 225 millicores and 672 MiB before Kubernetes overhead, inside the measured gateway budget.
- The first increment does not provide image signing or SBOM evidence; those remain later M3 work.

## Rejected alternatives

- Trusting a SPIFFE ID copied directly from Falco fields: it would not independently verify attribution.
- Giving the adapter cluster-wide pod-list permissions: unnecessary for one isolated namespace.
- Detecting reads of real host secrets: violates the bounded lab scenario and provides no benefit for this milestone.
- Installing a full SIEM or observability stack: exceeds the resource-aware vertical-slice goal.
