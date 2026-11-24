# ADR-0010: Local digital-twin topology and blast-radius baseline

## Status

Accepted

## Context

VajraMesh needs a topology model before it can compare predicted and observed
failure impact. The current gateway has seven relevant entities, not the scale
that would justify a separate graph database, another credential boundary, or
a continuously running graph service. A useful first model must still preserve
stable identity, observation time, relationship meaning, and deterministic
query behavior.

## Decision

Store the first operational graph in the control plane's existing SQLite
database:

1. Nodes use caller-supplied canonical IDs and a validated resource kind.
2. Edges receive a deterministic ID derived from source, relationship, and
   target, making repeated observations idempotent.
3. Every node and edge records a normalized UTC observation time. Older
   observations are counted but cannot overwrite newer state.
4. Each edge explicitly declares failure propagation as `none`,
   `source_to_target`, `target_to_source`, or `bidirectional`; relationship
   names alone never imply impact. `none` preserves observational relationships
   such as telemetry emission without asserting failure propagation.
5. Blast-radius queries use a deterministic breadth-first traversal, return
   shortest evidence paths, stop at a caller-bounded depth from 1 through 8,
   and terminate safely in cyclic graphs.
6. Topology writes are transactional and fail closed if an edge references an
   unknown node.

The external JSON contract and API do not expose SQLite details. A later graph
adapter can implement the same behavior if measured scale or query complexity
requires it.

## Consequences

- The gateway gains a persistent, auditable digital-twin baseline without new
  services, permissions, cloud cost, or material resource usage.
- Explicit propagation direction prevents ambiguous dependency labels from
  silently producing incorrect impact predictions.
- The result is deterministic topology reasoning, not a learned probability or
  a claim that every runtime dependency has been discovered.
- Multi-cluster observation, automatic Kubernetes discovery, prediction versus
  observation scoring, and graph-database evaluation remain later M4 work.
