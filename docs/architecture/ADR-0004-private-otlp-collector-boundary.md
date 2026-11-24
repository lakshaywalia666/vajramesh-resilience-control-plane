# ADR-0004: Use a private Collector and narrow canonical adapter

- Status: accepted
- Date: 2026-08-05

## Context

The first M1 increment proved the canonical event semantics with a direct custom span exporter. The workload now needs standard telemetry transport and measured metrics without deploying an observability stack larger than the gateway requires.

## Decision

- Applications export standard OTLP/HTTP protobuf traces and metrics.
- A digest-pinned OpenTelemetry Collector receives, memory-limits, batches, and forwards both signals.
- A small adapter accepts only OTLP protobuf, maps explicitly tagged spans and metric points to the canonical event contract, and sends them to the control plane.
- Deterministic event IDs make Collector retries idempotent.
- SQLite operations are serialized because the built-in HTTP server handles requests concurrently.
- Kubernetes NetworkPolicy permits only payment-to-Collector, Collector-to-adapter, and adapter-to-control-plane traffic.
- Collector, adapter, control plane, and payment services remain private `ClusterIP` services with non-root restricted containers and resource limits.

## Consequences

- Workloads no longer depend on the VajraMesh event API.
- The initial Collector increment produced three trace events and two measured metric events correlated by one trace ID. ADR-0005 subsequently moved SLO classification out of the workload.
- The Collector can retry transient failures without duplicating evidence.
- The added Collector and adapter currently consume about 54 MiB combined on the gateway.
- Prometheus, Grafana, Loki, Tempo, PostgreSQL, and NATS remain deferred until a measured requirement justifies their cost.
