# ADR-0003: Prove span semantics before adding the Collector stack

- Status: accepted
- Date: 2026-08-05

## Context

M1 must replace synthetic incidents with real application telemetry. Deploying a Collector, metrics store, logs store, traces store, and event bus simultaneously would make it difficult to distinguish telemetry-contract errors from infrastructure errors.

## Decision

- Instrument the first VajraRange payment workload with OpenTelemetry Python SDK `1.44.0`.
- Create nested spans for checkout, deployment, database, and SLO operations.
- Convert only spans explicitly tagged with `vajramesh.event_type` into canonical events.
- Preserve trace and span IDs, duration, service identity, evidence attributes, commit, and image fields.
- Use a synchronous custom exporter only for this deterministic lab increment.
- Restrict its egress to the control-plane service with Kubernetes NetworkPolicy.
- Insert an OpenTelemetry Collector and standard OTLP exporter in the next increment; the canonical mapping remains an adapter behind the Collector.

## Consequences

- The root-cause and remediation path is proven with real OpenTelemetry span semantics now.
- The temporary exporter is not the production transport and must not become a general direct-write bypass.
- Collector adoption can be tested against a working semantic baseline.

The next increment was completed by ADR-0004. The temporary direct exporter has been removed from the live payment workload.
