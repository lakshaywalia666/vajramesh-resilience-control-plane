# ADR-0009: Offline signed SBOM evidence for the local image path

## Status

Accepted

## Context

VajraMesh application images are built on the workstation and imported into
the gateway's K3s containerd store. There is no required container registry in
the current local-first architecture. BuildKit reports the build's OCI image
index digest while K3s reports the imported runtime image ID. Both identifiers
are content-addressed, but they are not interchangeable.

Adding a registry only to attach signatures would introduce credentials,
storage, network availability, and possible cost before the working path needs
them. Treating a mutable image tag or an unsigned SBOM as proof would not meet
the evidence standard.

## Decision

The implemented supply-chain slice covers `vajramesh/payment-service:0.5.0`,
`vajramesh/control-plane:0.6.0`, `vajramesh/otel-adapter:0.3.0`, and
`vajramesh/falco-adapter:0.2.0`. Each first-party runtime image uses an offline
signed evidence envelope:

1. The image carries OCI source, revision, and version labels.
2. Syft `1.50.0` produces an SPDX JSON SBOM from the local Docker image.
3. The evidence envelope binds the full Git commit, Docker build digest, live
   K3s runtime digest, SBOM SHA-256, package count, and public-key
   SHA-256.
4. Cosign `3.1.3` signs the envelope as a Sigstore bundle with an encrypted
   lab key. The private key and its DPAPI-protected password stay outside the
   repository; only the public key is committed.
5. The verifier independently checks the Cosign signature, public-key hash,
   SBOM hash and structure, package count, and live pod image ID. Any mismatch
   fails closed and produces no verified event.
6. A successful check maps to the backward-compatible canonical event
   `deployment.attested` and can be ingested through the existing private
   control-plane endpoint.

Tool downloads are version- and SHA-256-pinned. The verifier has no Kubernetes
permissions of its own; the operator script uses the existing local kubeconfig
only to read the ready pod's reported image ID.

## Consequences

- Evidence can be generated and verified without paid cloud resources, a
  registry credential, or a continuously running scanner.
- The signed envelope makes the relationship between the SBOM, build revision,
  and actually running image explicit.
- CI verifies every committed application evidence set with the public key and
  a pinned Cosign binary, but cannot independently query the private gateway.
- This is a lab-mode signed attestation, not a registry-native OCI signature,
  transparency-log proof, admission policy, or production KMS design.
- When VajraMesh adopts a required registry, the same evidence contract can
  move to digest-addressed OCI signatures and attestations without changing
  the canonical event schema.
