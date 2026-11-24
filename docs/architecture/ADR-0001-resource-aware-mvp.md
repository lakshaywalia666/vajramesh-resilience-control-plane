# ADR-0001: Start with a resource-aware modular vertical slice

- Status: accepted
- Date: 2026-08-05

## Context

The target architecture includes Kubernetes, PostgreSQL, NATS, ClickHouse, a graph database, observability stores, policy engines, ML services, and multiple agents. Running all of them continuously would exceed the useful capacity of the available 16 GB gateway and 8 GB development machine before the product path is proven.

## Decision

M0 is one Python process with explicit domain boundaries and SQLite persistence. It implements the final safety shape from the beginning: evidence-based recommendation, policy decision, approval, an auditable GitOps proposal, and recovery verification.

The canonical event and action contracts are stable seams. Later adapters will replace components in this order:

1. PostgreSQL replaces SQLite when concurrent writers or remote access are needed.
2. NATS JetStream fronts event ingestion when cluster agents exist.
3. OPA replaces the local deterministic policy adapter after policy cases are stable.
4. A graph store is added only after relationship queries exceed recursive SQL/materialized views.
5. Statistical and learned rankers run beside the deterministic baseline and must beat it in evaluation.

## Consequences

- The first scenario runs now with no cloud, Docker daemon, or downloaded package.
- The repository exposes fewer operational failure modes during early development.
- M0 is not a production control plane and does not claim distributed durability.
- Interfaces, tests, and audit semantics matter more than the initial adapter technology.
