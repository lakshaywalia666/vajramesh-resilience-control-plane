from __future__ import annotations

import json
import os
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.request import Request, urlopen

from .kubernetes import KubernetesPodResolver
from .mapping import AlertRejected, canonical_event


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


class Handler(BaseHTTPRequestHandler):
    server_version = "VajraMeshFalcoAdapter/0.2"
    resolver = KubernetesPodResolver()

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
        if self.path == "/health":
            self.send_json(HTTPStatus.OK, {"status": "ok", "service": "falco-adapter"})
        else:
            self.send_json(HTTPStatus.NOT_FOUND, {"error": "route not found"})

    def do_POST(self) -> None:  # noqa: N802
        try:
            if self.path != "/falco":
                self.send_json(HTTPStatus.NOT_FOUND, {"error": "route not found"})
                return
            if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
                raise AlertRejected("only JSON Falco alerts are accepted")
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > 256_000:
                raise AlertRejected("Falco alert must be between 1 byte and 256 KB")
            alert = json.loads(self.rfile.read(length))
            if not isinstance(alert, dict):
                raise AlertRejected("Falco alert must be a JSON object")
            event = canonical_event(alert, self.resolver)
            post_event(event)
            self.send_json(HTTPStatus.ACCEPTED, {"event_id": event["event_id"], "accepted": True})
        except (AlertRejected, json.JSONDecodeError) as exc:
            print(f"Falco alert rejected: {exc}", flush=True)
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
        except (OSError, TimeoutError) as exc:
            print(f"Falco delivery failed: {exc}", flush=True)
            self.send_json(HTTPStatus.BAD_GATEWAY, {"error": "evidence delivery failed"})


def main() -> None:
    host = os.getenv("VAJRAMESH_FALCO_ADAPTER_HOST", "0.0.0.0")
    port = int(os.getenv("VAJRAMESH_FALCO_ADAPTER_PORT", "8766"))
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"falco-adapter listening on http://{host}:{port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
