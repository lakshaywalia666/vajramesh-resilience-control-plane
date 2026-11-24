# ADR-0012: Local logical-cluster boundary

## Status

Accepted

## Context

M4 needs a second failure domain before using scarce cloud budget. The gateway
is one physical K3s node, so creating another namespace cannot provide node,
power, network, or site redundancy. It can still validate multi-cluster graph
identity, isolation, delivery permissions, and repeatable blast-radius scoring
without presenting simulation as physical resilience.

## Decision

1. Represent the second logical cluster as the `vajraedge` namespace, labeled
   with the stable cluster identity `edge-lab`.
2. Give the namespace a four-pod ceiling, 100 millicores of requested CPU,
   128 MiB of requested memory, restricted Pod Security, default-deny network
   policy, and no persistent-volume claims.
3. Run one `cluster-heartbeat` deployment using the same digest-pinned Python
   runtime already used by the bounded runtime probe. It receives no service
   account token, has no public ingress, uses a read-only filesystem, drops all
   Linux capabilities, and requests 5 millicores and 16 MiB.
4. Model `cluster:edge-lab`, its heartbeat service, and the edge checkout
   journey as distinct topology nodes. A `peered_with` edge records the logical
   relationship to the gateway with `impact_direction: none`.
5. Simulate logical-cluster loss by scaling only the heartbeat deployment to
   zero. Require zero ready replicas and zero ready service endpoints, score
   the predicted service and journey impact, and restore the original replica
   count in the shared guaranteed cleanup path.
6. Keep AWS, GCP, additional K3s nodes, and GPU resources out of this increment.

## Consequences

- The contract and scoring path are exercised across two cluster identities
  for negligible persistent cost and resource use.
- The result demonstrates logical isolation and model behavior, not physical
  high availability, disaster recovery, or multi-cloud failover.
- A later second machine or short-lived cloud agent can replace the simulated
  heartbeat while retaining the same topology and evaluation contracts.
