from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Any

from opentelemetry.proto.common.v1.common_pb2 import AnyValue, KeyValue
from opentelemetry.proto.metrics.v1.metrics_pb2 import Metric, NumberDataPoint
from opentelemetry.proto.trace.v1.trace_pb2 import Span

from .slo import evaluate


def any_value(value: AnyValue) -> Any:
    kind = value.WhichOneof("value")
    if kind == "array_value":
        return [any_value(item) for item in value.array_value.values]
    if kind == "kvlist_value":
        return attributes(value.kvlist_value.values)
    if kind == "bytes_value":
        return value.bytes_value.hex()
    return getattr(value, kind) if kind else None


def attributes(items: list[KeyValue] | Any) -> dict[str, Any]:
    return {item.key: any_value(item.value) for item in items}


def timestamp(nanoseconds: int) -> str:
    return (
        datetime.fromtimestamp(nanoseconds / 1_000_000_000, timezone.utc)
        .isoformat()
        .replace("+00:00", "Z")
    )


def event_id(identity: str) -> str:
    return "evt_otel_" + hashlib.sha256(identity.encode("utf-8")).hexdigest()[:20]


def base_event(
    resource: dict[str, Any], event_type: str, service: str, trace_id: str, time_unix_nano: int
) -> dict[str, Any]:
    return {
        "timestamp": timestamp(time_unix_nano),
        "cluster": str(resource.get("vajramesh.cluster", "development-cluster")),
        "namespace": str(resource.get("k8s.namespace.name", "vajrarange")),
        "service": service,
        "event_type": event_type,
        "source": "opentelemetry-collector",
        "trace_id": trace_id or None,
        "workload_identity": resource.get("service.instance.id"),
    }


def span_event(resource: dict[str, Any], span: Span) -> dict[str, Any] | None:
    values = attributes(span.attributes)
    event_type = values.get("vajramesh.event_type")
    if not event_type:
        return None
    trace_id = span.trace_id.hex()
    span_id = span.span_id.hex()
    service = str(values.get("vajramesh.service") or resource.get("service.name", "unknown-service"))
    result = base_event(resource, str(event_type), service, trace_id, span.end_time_unix_nano)
    result["event_id"] = event_id(f"span:{trace_id}:{span_id}:{event_type}")
    result["commit"] = values.get("code.commit")
    result["image_digest"] = values.get("container.image.digest")
    result["attributes"] = {
        "correlation_key": str(values.get("vajramesh.correlation_key") or trace_id),
        "duration_ms": round((span.end_time_unix_nano - span.start_time_unix_nano) / 1_000_000, 3),
        "span_id": span_id,
        "span_name": span.name,
        "otel_status": {0: "UNSET", 1: "OK", 2: "ERROR"}.get(span.status.code, "UNKNOWN"),
        **{key: value for key, value in values.items() if key.startswith("evidence.")},
    }
    return result


def metric_value(metric: Metric, point: Any) -> dict[str, Any]:
    data_type = metric.WhichOneof("data")
    if data_type == "histogram":
        return {
            "count": point.count,
            "sum": point.sum,
            "min": point.min if point.HasField("min") else None,
            "max": point.max if point.HasField("max") else None,
        }
    if isinstance(point, NumberDataPoint):
        value_type = point.WhichOneof("value")
        return {"value": getattr(point, value_type)}
    return {}


def metric_event(resource: dict[str, Any], metric: Metric, point: Any) -> dict[str, Any] | None:
    values = attributes(point.attributes)
    measurement = metric_value(metric, point)
    evaluation = evaluate(metric.name, measurement, values)
    event_type = values.get("vajramesh.event_type") or (
        evaluation.event_type if evaluation else None
    )
    if not event_type:
        return None
    correlation_key = str(values.get("vajramesh.correlation_key", ""))
    trace_id = correlation_key if len(correlation_key) == 32 else ""
    service = str(values.get("vajramesh.service") or resource.get("service.name", "unknown-service"))
    result = base_event(resource, str(event_type), service, trace_id, point.time_unix_nano)
    identity = f"metric:{metric.name}:{point.start_time_unix_nano}:{point.time_unix_nano}:{correlation_key}"
    result["event_id"] = event_id(identity)
    result["commit"] = values.get("code.commit")
    result["image_digest"] = values.get("container.image.digest")
    result["attributes"] = {
        "correlation_key": correlation_key or result["event_id"],
        "metric_name": metric.name,
        "unit": metric.unit,
        **measurement,
        **(evaluation.evidence if evaluation else {}),
        **{key: value for key, value in values.items() if key.startswith("evidence.")},
    }
    return result
