# ADR-0005: Evaluate SLOs from raw metric values

- Status: accepted
- Date: 2026-08-06

## Context

The first metric increment proved transport by having the payment workload label its own measurements as incident events. That verified correlation but did not independently decide whether an objective had been violated.

## Decision

- The payment workload emits raw OTLP histogram and counter points with trace correlation, service identity, and an SLO name.
- The workload does not set `vajramesh.event_type` on metric points.
- A pure evaluator module behind the Collector owns two lab objectives: checkout latency must not exceed 250 ms and checkout error ratio must not exceed 5%.
- Only measurements carrying the expected SLO identity are evaluated.
- Values within the objective create no canonical event.
- Violations produce `slo.breached` or `metric.error_rate_high` events with objective, threshold, observed value, and raw measurement evidence.
- Explicitly tagged metrics remain backward compatible with the canonical adapter.

## Consequences

- Incident evidence now reflects an independent calculation rather than a workload assertion.
- A healthy checkout is verified to produce zero incidents.
- The controlled bad release produces two trace-derived events and two evaluator-derived metric events correlated by one trace ID.
- Objectives are intentionally fixed lab policy for this increment. A later policy/configuration adapter can externalize them without coupling evaluation logic to HTTP or Kubernetes.
