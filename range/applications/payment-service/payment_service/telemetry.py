from __future__ import annotations

import os

from opentelemetry import metrics, trace
from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import SERVICE_NAME, Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor


def slo_metric_attributes(
    trace_id: str, slo_name: str, **context: str | int | float
) -> dict[str, str | int | float]:
    result: dict[str, str | int | float] = {
        "vajramesh.correlation_key": trace_id,
        "vajramesh.service": "payment-service",
        "vajramesh.slo.name": slo_name,
    }
    result.update({f"vajramesh.slo.{key}": value for key, value in context.items()})
    return result


def configure_telemetry() -> tuple[trace.Tracer, metrics.Meter]:
    endpoint = os.getenv(
        "OTEL_EXPORTER_OTLP_ENDPOINT",
        "http://otel-collector.observability.svc.cluster.local:4318",
    ).rstrip("/")
    resource = Resource.create(
        {
            SERVICE_NAME: "payment-service",
            "k8s.namespace.name": os.getenv("VAJRAMESH_NAMESPACE", "vajrarange"),
            "vajramesh.cluster": os.getenv("VAJRAMESH_CLUSTER", "development-cluster"),
        }
    )

    tracer_provider = TracerProvider(resource=resource)
    tracer_provider.add_span_processor(
        SimpleSpanProcessor(OTLPSpanExporter(endpoint=endpoint + "/v1/traces"))
    )
    trace.set_tracer_provider(tracer_provider)

    metric_reader = PeriodicExportingMetricReader(
        OTLPMetricExporter(endpoint=endpoint + "/v1/metrics"), export_interval_millis=1000
    )
    meter_provider = MeterProvider(resource=resource, metric_readers=[metric_reader])
    metrics.set_meter_provider(meter_provider)

    return (
        trace.get_tracer("vajramesh.vajrarange.payment", "0.5.0"),
        metrics.get_meter("vajramesh.vajrarange.payment", "0.5.0"),
    )
