from __future__ import annotations

import json
import os
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlparse

from opentelemetry import trace
from opentelemetry.trace import Status, StatusCode

from .telemetry import configure_telemetry, slo_metric_attributes
from .identity import WorkloadIdentityError, verified_spiffe_id


TRACER, METER = configure_telemetry()
CHECKOUT_DURATION = METER.create_histogram(
    "checkout.duration", unit="ms", description="Observed checkout duration"
)
CHECKOUT_ERRORS = METER.create_counter(
    "checkout.errors", unit="{error}", description="Checkout failures"
)


class Handler(BaseHTTPRequestHandler):
    server_version = "VajraRangePayment/0.4"

    def log_message(self, format: str, *args: Any) -> None:
        print(f"{self.address_string()} - {format % args}", flush=True)

    def send_json(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path == "/health":
            self.send_json(HTTPStatus.OK, {"status": "ok", "service": "payment-service"})
            return
        if parsed.path == "/identity":
            try:
                identity = verified_spiffe_id()
            except WorkloadIdentityError as exc:
                self.send_json(HTTPStatus.SERVICE_UNAVAILABLE, {"error": str(exc)})
                return
            self.send_json(
                HTTPStatus.OK,
                {"identity": identity, "verified": True, "credential_exposed": False},
            )
            return
        if parsed.path != "/checkout":
            self.send_json(HTTPStatus.NOT_FOUND, {"error": "route not found"})
            return
        scenario = parse_qs(parsed.query).get("scenario", ["healthy"])[0]
        if scenario == "bad_release":
            self.bad_release()
        else:
            self.healthy_checkout()

    def healthy_checkout(self) -> None:
        started = time.monotonic()
        with TRACER.start_as_current_span("checkout") as span:
            span.set_attribute("http.request.method", "GET")
            span.set_attribute("http.route", "/checkout")
            time.sleep(0.01)
            trace_id = f"{span.get_span_context().trace_id:032x}"
            CHECKOUT_DURATION.record(
                round((time.monotonic() - started) * 1000, 3),
                slo_metric_attributes(trace_id, "checkout-latency"),
            )
        self.send_json(HTTPStatus.OK, {"status": "approved", "trace_id": trace_id})

    def bad_release(self) -> None:
        started = time.monotonic()
        with TRACER.start_as_current_span("checkout.bad-release") as root:
            trace_id = f"{root.get_span_context().trace_id:032x}"
            with TRACER.start_as_current_span(
                "deployment.changed",
                attributes={
                    "vajramesh.event_type": "deployment.changed",
                    "vajramesh.service": "payment-service",
                    "code.commit": "bad-release-d821fe9",
                    "evidence.replicas_before": 3,
                    "evidence.replicas_after": 2,
                },
            ):
                time.sleep(0.01)
            with TRACER.start_as_current_span(
                "postgres.query",
                attributes={
                    "vajramesh.event_type": "database.latency_high",
                    "vajramesh.service": "postgresql",
                    "db.system.name": "postgresql",
                    "evidence.latency_ms": 350,
                },
            ) as database_span:
                time.sleep(0.35)
                database_span.set_status(Status(StatusCode.ERROR, "simulated slow query"))
            with TRACER.start_as_current_span(
                "checkout.slo",
                attributes={
                    "vajramesh.service": "payment-service",
                    "vajramesh.slo.name": "checkout-latency",
                },
            ) as slo_span:
                slo_span.set_status(Status(StatusCode.ERROR, "checkout latency SLO breached"))
            root.set_status(Status(StatusCode.ERROR, "bad release scenario"))
            duration_ms = round((time.monotonic() - started) * 1000, 3)
            CHECKOUT_DURATION.record(
                duration_ms,
                slo_metric_attributes(
                    trace_id,
                    "checkout-latency",
                ),
            )
            CHECKOUT_ERRORS.add(
                1,
                slo_metric_attributes(
                    trace_id,
                    "checkout-error-rate",
                    requests=1,
                ),
            )
        self.send_json(
            HTTPStatus.SERVICE_UNAVAILABLE,
            {"status": "degraded", "scenario": "bad_release", "trace_id": trace_id},
        )


def main() -> None:
    host = os.getenv("PAYMENT_HOST", "0.0.0.0")
    port = int(os.getenv("PAYMENT_PORT", "8081"))
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"payment-service listening on http://{host}:{port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
