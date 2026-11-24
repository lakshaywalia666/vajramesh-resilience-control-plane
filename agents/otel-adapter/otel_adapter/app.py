from __future__ import annotations

import json
import os
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.request import Request, urlopen

from opentelemetry.proto.collector.metrics.v1.metrics_service_pb2 import (
    ExportMetricsServiceRequest,
    ExportMetricsServiceResponse,
)
from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import (
    ExportTraceServiceRequest,
    ExportTraceServiceResponse,
)

from .mapping import attributes, metric_event, span_event


CONTROL_PLANE = os.getenv(
    "VAJRAMESH_CONTROL_PLANE_URL",
    "http://vajramesh-control-plane.vajramesh-system.svc.cluster.local:8080",
).rstrip("/")


def post_event(payload: dict[str, Any]) -> None:
    request = Request(
        CONTROL_PLANE + "/api/v1/events",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urlopen(request, timeout=3) as response:
        if not 200 <= response.status < 300:
            raise OSError(f"control plane returned {response.status}")


def trace_events(message: ExportTraceServiceRequest) -> list[dict[str, Any]]:
    result = []
    for resource_spans in message.resource_spans:
        resource = attributes(resource_spans.resource.attributes)
        for scope_spans in resource_spans.scope_spans:
            for span in scope_spans.spans:
                event = span_event(resource, span)
                if event:
                    result.append(event)
    return result


def metric_events(message: ExportMetricsServiceRequest) -> list[dict[str, Any]]:
    result = []
    for resource_metrics in message.resource_metrics:
        resource = attributes(resource_metrics.resource.attributes)
        for scope_metrics in resource_metrics.scope_metrics:
            for metric in scope_metrics.metrics:
                data_type = metric.WhichOneof("data")
                data = getattr(metric, data_type) if data_type else None
                for point in getattr(data, "data_points", []):
                    event = metric_event(resource, metric, point)
                    if event:
                        result.append(event)
    return result


class Handler(BaseHTTPRequestHandler):
    server_version = "VajraMeshOTLPAdapter/0.3"

    def log_message(self, format: str, *args: Any) -> None:
        print(f"{self.address_string()} - {format % args}", flush=True)

    def send_protobuf(self, status: int, message: Any) -> None:
        body = message.SerializeToString()
        self.send_response(status)
        self.send_header("Content-Type", "application/x-protobuf")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        if self.path != "/health":
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        body = b'{"status":"ok","service":"otel-adapter"}'
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:  # noqa: N802
        try:
            if self.headers.get("Content-Type", "").split(";")[0] != "application/x-protobuf":
                raise ValueError("only OTLP protobuf is accepted")
            length = int(self.headers.get("Content-Length", "0"))
            if length > 4_000_000:
                raise ValueError("OTLP request exceeds 4 MB")
            body = self.rfile.read(length)
            if self.path == "/v1/traces":
                message = ExportTraceServiceRequest.FromString(body)
                for event in trace_events(message):
                    post_event(event)
                self.send_protobuf(HTTPStatus.OK, ExportTraceServiceResponse())
                return
            if self.path == "/v1/metrics":
                message = ExportMetricsServiceRequest.FromString(body)
                for event in metric_events(message):
                    post_event(event)
                self.send_protobuf(HTTPStatus.OK, ExportMetricsServiceResponse())
                return
            self.send_error(HTTPStatus.NOT_FOUND)
        except (OSError, ValueError) as exc:
            print(f"OTLP request failed: {exc}", flush=True)
            self.send_error(HTTPStatus.BAD_GATEWAY, str(exc))


def main() -> None:
    host = os.getenv("VAJRAMESH_OTEL_ADAPTER_HOST", "0.0.0.0")
    port = int(os.getenv("VAJRAMESH_OTEL_ADAPTER_PORT", "4318"))
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"otel-adapter listening on http://{host}:{port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
