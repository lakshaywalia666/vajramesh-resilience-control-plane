from __future__ import annotations

import json
import re
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlsplit

from .dashboard import dashboard_document
from .service import VajraMeshService


def openapi_document() -> dict[str, Any]:
    return {
        "openapi": "3.1.0",
        "info": {"title": "VajraMesh API", "version": "1.3.0"},
        "paths": {
            "/": {"get": {"summary": "Read-only operator console"}},
            "/health": {"get": {"summary": "Health check"}},
            "/api/v1/system/summary": {"get": {"summary": "Read safe operator summary"}},
            "/api/v1/events": {"post": {"summary": "Ingest a canonical event"}},
            "/api/v1/incidents": {"get": {"summary": "List incidents"}},
            "/api/v1/incidents/{incident_id}": {"get": {"summary": "Get incident evidence"}},
            "/api/v1/incidents/{incident_id}/remediations": {
                "post": {"summary": "Submit a policy-gated action request"}
            },
            "/api/v1/remediations/{remediation_id}/approve": {
                "post": {"summary": "Approve and create a GitOps proposal"}
            },
            "/api/v1/remediations/{remediation_id}/verify": {
                "post": {"summary": "Record recovery verification"}
            },
            "/api/v1/topology": {
                "get": {"summary": "Read the operational digital twin"},
                "post": {"summary": "Ingest a topology observation"},
            },
            "/api/v1/topology/blast-radius": {
                "get": {"summary": "Predict deterministic failure propagation"}
            },
            "/api/v1/topology/evaluations": {
                "get": {"summary": "List persisted blast-radius evaluations"},
                "post": {"summary": "Compare predicted and observed blast radius"},
            },
            "/api/v1/knowledge/search": {
                "get": {"summary": "Retrieve cited, non-executable runbook evidence"}
            },
            "/api/v1/knowledge/explain": {
                "get": {"summary": "Build a deterministic explanation from cited evidence"}
            },
            "/api/v1/catalog/services": {
                "get": {"summary": "List evidence-backed service scorecards"},
                "post": {"summary": "Register service metadata without provisioning resources"},
            },
            "/api/v1/catalog/services/{service_id}": {
                "get": {"summary": "Read a service and its evidence-backed scorecard"}
            },
            "/api/v1/templates/python-api/preview": {
                "post": {"summary": "Preview a deterministic, non-executable Python API repository"}
            },
            "/api/v1/templates/python-api/requests": {
                "get": {"summary": "List persistent golden-path approval requests"},
                "post": {"summary": "Create an immutable, expiring golden-path request"},
            },
            "/api/v1/templates/python-api/requests/{request_id}": {
                "get": {"summary": "Read a golden-path request and immutable preview"}
            },
            "/api/v1/templates/python-api/requests/{request_id}/policy": {
                "post": {"summary": "Run fail-closed policy on an immutable preview"}
            },
            "/api/v1/templates/python-api/requests/{request_id}/approve": {
                "post": {"summary": "Approve the exact manifest digest once"}
            },
            "/api/v1/templates/python-api/requests/{request_id}/export": {
                "get": {"summary": "Export approved repository content without external creation"}
            },
            "/api/v1/demo": {"post": {"summary": "Run the complete local demonstration"}},
        },
    }


def make_handler(service: VajraMeshService) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        server_version = "VajraMesh/1.3.0"

        def log_message(self, format: str, *args: Any) -> None:
            request = urlsplit(self.path)
            print(f"{self.address_string()} - {self.command} {request.path}")

        def _send(self, status: int, payload: dict[str, Any] | list[Any]) -> None:
            body = json.dumps(payload, indent=2).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def _send_html(self, status: int, value: str) -> None:
            body = value.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                "connect-src 'self'; img-src 'self' data:; base-uri 'none'; "
                "form-action 'none'; frame-ancestors 'none'",
            )
            self.end_headers()
            self.wfile.write(body)

        def _body(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0"))
            if length > 1_000_000:
                raise ValueError("request body exceeds 1 MB")
            raw = self.rfile.read(length)
            value = json.loads(raw or b"{}")
            if not isinstance(value, dict):
                raise ValueError("request body must be a JSON object")
            return value

        def do_GET(self) -> None:  # noqa: N802
            request = urlsplit(self.path)
            path = request.path
            if path == "/":
                self._send_html(HTTPStatus.OK, dashboard_document())
                return
            if path == "/health":
                self._send(HTTPStatus.OK, {"status": "ok", "service": "vajramesh"})
                return
            if path == "/openapi.json":
                self._send(HTTPStatus.OK, openapi_document())
                return
            if path == "/api/v1/system/summary":
                self._send(HTTPStatus.OK, service.system_summary())
                return
            if path == "/api/v1/catalog/services":
                self._send(HTTPStatus.OK, service.catalog_services())
                return
            if path == "/api/v1/templates/python-api/requests":
                self._send(HTTPStatus.OK, service.golden_path_requests())
                return
            if path == "/api/v1/incidents":
                self._send(HTTPStatus.OK, {"items": service.store.list_incidents()})
                return
            if path == "/api/v1/topology":
                self._send(HTTPStatus.OK, service.store.topology())
                return
            if path == "/api/v1/topology/evaluations":
                self._send(HTTPStatus.OK, {"items": service.store.topology_evaluations()})
                return
            if path == "/api/v1/knowledge/search":
                try:
                    query = parse_qs(request.query, keep_blank_values=True)
                    search_value = query.get("q", [""])[0]
                    limit_value = query.get("limit", ["3"])[0]
                    self._send(
                        HTTPStatus.OK,
                        service.search_knowledge(search_value, int(limit_value)),
                    )
                except (ValueError, TypeError) as exc:
                    self._send(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return
            if path == "/api/v1/knowledge/explain":
                try:
                    query = parse_qs(request.query, keep_blank_values=True)
                    search_value = query.get("q", [""])[0]
                    limit_value = query.get("limit", ["3"])[0]
                    self._send(
                        HTTPStatus.OK,
                        service.explain_knowledge(search_value, int(limit_value)),
                    )
                except (ValueError, TypeError) as exc:
                    self._send(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return
            if path == "/api/v1/topology/blast-radius":
                try:
                    query = parse_qs(request.query, keep_blank_values=True)
                    node_id = query.get("node_id", [""])[0]
                    if not node_id:
                        raise ValueError("node_id query parameter is required")
                    depth_value = query.get("max_depth", ["4"])[0]
                    self._send(HTTPStatus.OK, service.blast_radius(node_id, int(depth_value)))
                except LookupError as exc:
                    self._send(HTTPStatus.NOT_FOUND, {"error": str(exc)})
                except (ValueError, TypeError) as exc:
                    self._send(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return
            match = re.fullmatch(r"/api/v1/incidents/([^/]+)", path)
            if match:
                incident = service.store.get_incident(match.group(1))
                if not incident:
                    self._send(HTTPStatus.NOT_FOUND, {"error": "incident not found"})
                else:
                    self._send(HTTPStatus.OK, incident)
                return
            match = re.fullmatch(r"/api/v1/catalog/services/([^/]+)", path)
            if match:
                try:
                    self._send(HTTPStatus.OK, service.catalog_service(match.group(1)))
                except LookupError as exc:
                    self._send(HTTPStatus.NOT_FOUND, {"error": str(exc)})
                return
            match = re.fullmatch(
                r"/api/v1/templates/python-api/requests/([^/]+)/export", path
            )
            if match:
                try:
                    self._send(HTTPStatus.OK, service.export_golden_path_request(match.group(1)))
                except LookupError as exc:
                    self._send(HTTPStatus.NOT_FOUND, {"error": str(exc)})
                except (ValueError, TypeError) as exc:
                    self._send(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return
            match = re.fullmatch(r"/api/v1/templates/python-api/requests/([^/]+)", path)
            if match:
                try:
                    self._send(HTTPStatus.OK, service.golden_path_request(match.group(1)))
                except LookupError as exc:
                    self._send(HTTPStatus.NOT_FOUND, {"error": str(exc)})
                return
            if path == "/api/v1/audit":
                self._send(HTTPStatus.OK, {"items": service.store.audit_records()})
                return
            self._send(HTTPStatus.NOT_FOUND, {"error": "route not found"})

        def do_POST(self) -> None:  # noqa: N802
            try:
                path = urlsplit(self.path).path
                if path == "/api/v1/events":
                    self._send(HTTPStatus.CREATED, service.ingest(self._body()))
                    return
                if path == "/api/v1/catalog/services":
                    self._send(HTTPStatus.CREATED, service.register_catalog_service(self._body()))
                    return
                if path == "/api/v1/templates/python-api/preview":
                    self._send(HTTPStatus.OK, service.preview_python_api(self._body()))
                    return
                if path == "/api/v1/templates/python-api/requests":
                    self._send(
                        HTTPStatus.CREATED,
                        service.create_golden_path_request(self._body()),
                    )
                    return
                if path == "/api/v1/topology":
                    self._send(HTTPStatus.OK, service.ingest_topology(self._body()))
                    return
                if path == "/api/v1/topology/evaluations":
                    self._send(HTTPStatus.CREATED, service.evaluate_blast_radius(self._body()))
                    return
                if path == "/api/v1/demo":
                    self._send(HTTPStatus.CREATED, service.run_demo())
                    return
                match = re.fullmatch(r"/api/v1/incidents/([^/]+)/remediations", path)
                if match:
                    self._send(
                        HTTPStatus.CREATED,
                        service.request_remediation(match.group(1), self._body()),
                    )
                    return
                match = re.fullmatch(
                    r"/api/v1/templates/python-api/requests/([^/]+)/policy", path
                )
                if match:
                    body = self._body()
                    if body:
                        raise ValueError("policy request body must be empty")
                    self._send(
                        HTTPStatus.OK,
                        service.evaluate_golden_path_request(match.group(1)),
                    )
                    return
                match = re.fullmatch(
                    r"/api/v1/templates/python-api/requests/([^/]+)/approve", path
                )
                if match:
                    self._send(
                        HTTPStatus.OK,
                        service.approve_golden_path_request(match.group(1), self._body()),
                    )
                    return
                match = re.fullmatch(r"/api/v1/remediations/([^/]+)/approve", path)
                if match:
                    body = self._body()
                    actor = str(body.get("actor", "human-approver"))
                    self._send(HTTPStatus.OK, service.store.approve_remediation(match.group(1), actor))
                    return
                match = re.fullmatch(r"/api/v1/remediations/([^/]+)/verify", path)
                if match:
                    body = self._body()
                    actor = str(body.get("actor", "verification-agent"))
                    recovered = body.get("recovered")
                    if not isinstance(recovered, bool):
                        raise ValueError("recovered must be a boolean")
                    self._send(
                        HTTPStatus.OK,
                        service.store.verify_remediation(match.group(1), actor, recovered),
                    )
                    return
                self._send(HTTPStatus.NOT_FOUND, {"error": "route not found"})
            except json.JSONDecodeError:
                self._send(HTTPStatus.BAD_REQUEST, {"error": "invalid JSON"})
            except LookupError as exc:
                self._send(HTTPStatus.NOT_FOUND, {"error": str(exc)})
            except (ValueError, TypeError) as exc:
                self._send(HTTPStatus.BAD_REQUEST, {"error": str(exc)})

    return Handler


def serve(service: VajraMeshService, host: str, port: int) -> None:
    server = ThreadingHTTPServer((host, port), make_handler(service))
    print(f"VajraMesh listening on http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
