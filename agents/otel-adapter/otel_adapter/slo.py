from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class SloRule:
    name: str
    metric_name: str
    event_type: str
    objective: str
    threshold: float


@dataclass(frozen=True)
class SloEvaluation:
    event_type: str
    evidence: dict[str, str | int | float]


RULES = {
    "checkout.duration": SloRule(
        name="checkout-latency",
        metric_name="checkout.duration",
        event_type="slo.breached",
        objective="maximum_ms",
        threshold=250.0,
    ),
    "checkout.errors": SloRule(
        name="checkout-error-rate",
        metric_name="checkout.errors",
        event_type="metric.error_rate_high",
        objective="maximum_ratio",
        threshold=0.05,
    ),
}


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def evaluate(
    metric_name: str, measurement: dict[str, Any], labels: dict[str, Any]
) -> SloEvaluation | None:
    rule = RULES.get(metric_name)
    if not rule or labels.get("vajramesh.slo.name") != rule.name:
        return None

    if rule.objective == "maximum_ms":
        observed = _number(measurement.get("max"))
        count = _number(measurement.get("count"))
        total = _number(measurement.get("sum"))
        if observed is None and count and total is not None:
            observed = total / count
        if observed is None or observed <= rule.threshold:
            return None
        return SloEvaluation(
            rule.event_type,
            {
                "evidence.slo": rule.name,
                "evidence.objective": rule.objective,
                "evidence.threshold_ms": rule.threshold,
                "evidence.observed_ms": round(observed, 3),
            },
        )

    errors = _number(measurement.get("value"))
    requests = _number(labels.get("vajramesh.slo.requests"))
    if errors is None or not requests or requests <= 0:
        return None
    observed_rate = errors / requests
    if observed_rate <= rule.threshold:
        return None
    return SloEvaluation(
        rule.event_type,
        {
            "evidence.slo": rule.name,
            "evidence.objective": rule.objective,
            "evidence.maximum_error_rate": rule.threshold,
            "evidence.observed_error_rate": round(observed_rate, 6),
            "evidence.errors": errors,
            "evidence.requests": requests,
        },
    )
