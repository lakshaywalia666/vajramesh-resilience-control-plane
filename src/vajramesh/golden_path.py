from __future__ import annotations

import hashlib
import json
import re
from typing import Any

from .models import GoldenPathRequest


TEMPLATE_ID = "python-api"
TEMPLATE_VERSION = "1.0.0"
PYTHON_IMAGE = (
    "python:3.12-slim@sha256:"
    "646fb0bca3dd3ea1bcc6feb72c17ed16eed6e10cffc732fcc1478bd3e7f02d7b"
)


def _package_name(service_id: str) -> str:
    return re.sub(r"[-.]", "_", service_id)


def _render_files(request: GoldenPathRequest) -> dict[str, str]:
    service = request.service_id
    package = _package_name(service)
    slo = f"{request.slo_target:g}"
    return {
        ".dockerignore": ".git\n.venv\n__pycache__\n*.pyc\n.coverage\n",
        ".github/workflows/ci.yml": f'''name: CI

on:
  pull_request:
  push:
    branches: [main]

permissions:
  contents: read

jobs:
  test:
    runs-on: ubuntu-24.04
    timeout-minutes: 5
    steps:
      - uses: actions/checkout@d23441a48e516b6c34aea4fa41551a30e30af803
      - uses: actions/setup-python@ece7cb06caefa5fff74198d8649806c4678c61a1
        with:
          python-version: "3.12"
      - run: python -m unittest discover -s tests -v
        env:
          PYTHONPATH: src
''',
        ".gitignore": ".venv/\n__pycache__/\n*.py[cod]\n.coverage\ndist/\nbuild/\n",
        "Dockerfile": f'''FROM {PYTHON_IMAGE}

WORKDIR /app
COPY src/ src/
RUN addgroup --system app && adduser --system --ingroup app app
USER app
EXPOSE 8080
ENTRYPOINT ["python", "-m", "{package}.app"]
''',
        "README.md": f'''# {service}

{request.description}

Owner: {request.owner}

## Local verification

```powershell
$env:PYTHONPATH = "src"
python -m unittest discover -s tests -v
python -m {package}.app
```

The service exposes `/health`, `/ready`, and `/` on port 8080. The generated
repository is a preview until platform policy and a human reviewer approve
external creation.
''',
        "SECURITY.md": f'''# Security

Report vulnerabilities privately to the {request.owner} team. Do not include
credentials, personal data, or production telemetry in an issue.

The container runs as a non-root user with a read-only root filesystem. The
Kubernetes workload drops all Linux capabilities and disables token mounting.
''',
        "deploy/deployment.yaml": f'''apiVersion: apps/v1
kind: Deployment
metadata:
  name: {service}
  namespace: {request.namespace}
spec:
  replicas: 1
  selector:
    matchLabels:
      app.kubernetes.io/name: {service}
  template:
    metadata:
      labels:
        app.kubernetes.io/name: {service}
    spec:
      automountServiceAccountToken: false
      securityContext:
        runAsNonRoot: true
        seccompProfile:
          type: RuntimeDefault
      containers:
        - name: api
          image: REPLACE_WITH_SIGNED_IMAGE_DIGEST
          ports:
            - name: http
              containerPort: 8080
          readinessProbe:
            httpGet:
              path: /ready
              port: http
          livenessProbe:
            httpGet:
              path: /health
              port: http
          resources:
            requests:
              cpu: 25m
              memory: 32Mi
            limits:
              cpu: 250m
              memory: 128Mi
          securityContext:
            allowPrivilegeEscalation: false
            capabilities:
              drop: [ALL]
            readOnlyRootFilesystem: true
''',
        "deploy/networkpolicy.yaml": f'''apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: {service}
  namespace: {request.namespace}
spec:
  podSelector:
    matchLabels:
      app.kubernetes.io/name: {service}
  policyTypes: [Ingress, Egress]
  ingress:
    - from:
        - namespaceSelector:
            matchLabels:
              platform.vajramesh.dev/ingress: allowed
      ports:
        - protocol: TCP
          port: 8080
  egress:
    - to:
        - namespaceSelector:
            matchLabels:
              kubernetes.io/metadata.name: kube-system
      ports:
        - protocol: UDP
          port: 53
        - protocol: TCP
          port: 53
''',
        "deploy/service.yaml": f'''apiVersion: v1
kind: Service
metadata:
  name: {service}
  namespace: {request.namespace}
spec:
  selector:
    app.kubernetes.io/name: {service}
  ports:
    - name: http
      port: 80
      targetPort: http
  type: ClusterIP
''',
        "pyproject.toml": f'''[build-system]
requires = ["setuptools>=75,<76"]
build-backend = "setuptools.build_meta"

[project]
name = "{service}"
version = "0.1.0"
description = "{request.description}"
requires-python = ">=3.12"
dependencies = []

[tool.setuptools.packages.find]
where = ["src"]
''',
        f"src/{package}/__init__.py": '__version__ = "0.1.0"\n',
        f"src/{package}/app.py": f'''from __future__ import annotations

import json
import os
import re
from datetime import UTC, datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        return

    def do_GET(self) -> None:
        routes = {{
            "/": (HTTPStatus.OK, {{"service": "{service}", "status": "running"}}),
            "/health": (HTTPStatus.OK, {{"status": "ok"}}),
            "/ready": (HTTPStatus.OK, {{"status": "ready"}}),
        }}
        status, body = routes.get(
            self.path, (HTTPStatus.NOT_FOUND, {{"error": "not found"}})
        )
        traceparent = self.headers.get("traceparent", "")
        match = re.fullmatch(r"00-([0-9a-f]{{32}})-[0-9a-f]{{16}}-[0-9a-f]{{2}}", traceparent)
        telemetry = {{
            "timestamp": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            "service": "{service}",
            "event": "http.request",
            "method": "GET",
            "path": self.path,
            "status_code": int(status),
            "trace_id": match.group(1) if match else None,
        }}
        print(json.dumps(telemetry, separators=(",", ":")), flush=True)
        payload = json.dumps(body, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(payload)


def main() -> None:
    port = int(os.environ.get("PORT", "8080"))
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()


if __name__ == "__main__":
    main()
''',
        "tests/test_app.py": f'''import json
import threading
import unittest
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import urlopen

from {package}.app import Handler


class AppTest(unittest.TestCase):
    def setUp(self) -> None:
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{{self.server.server_port}}"

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    def test_health_and_readiness(self) -> None:
        with urlopen(f"{{self.base}}/health", timeout=2) as response:
            self.assertEqual({{"status": "ok"}}, json.load(response))
        with urlopen(f"{{self.base}}/ready", timeout=2) as response:
            self.assertEqual({{"status": "ready"}}, json.load(response))

    def test_unknown_route_fails_closed(self) -> None:
        with self.assertRaises(HTTPError) as context:
            urlopen(f"{{self.base}}/missing", timeout=2)
        self.assertEqual(404, context.exception.code)


if __name__ == "__main__":
    unittest.main()
''',
        "vajramesh.yaml": f'''apiVersion: platform.vajramesh.dev/v1alpha1
kind: ServiceRegistration
metadata:
  serviceId: {service}
spec:
  owner: {request.owner}
  lifecycle: experimental
  tier: {request.tier}
  dataClassification: {request.data_classification}
  namespace: {request.namespace}
  sloTarget: {slo}
''',
    }


def generate_python_api(request: GoldenPathRequest) -> dict[str, Any]:
    rendered = _render_files(request)
    files = []
    for path in sorted(rendered):
        content = rendered[path]
        encoded = content.encode("utf-8")
        files.append(
            {
                "path": path,
                "content": content,
                "bytes": len(encoded),
                "sha256": hashlib.sha256(encoded).hexdigest(),
            }
        )
    identity = json.dumps(
        [{"path": item["path"], "sha256": item["sha256"]} for item in files],
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return {
        "template_id": TEMPLATE_ID,
        "template_version": TEMPLATE_VERSION,
        "request": request.to_dict(),
        "file_count": len(files),
        "files": files,
        "manifest_sha256": hashlib.sha256(identity).hexdigest(),
        "controls": {
            "dependency_free_runtime": True,
            "non_root_container": True,
            "read_only_root_filesystem": True,
            "default_deny_network_intent": True,
            "health_and_readiness_probes": True,
            "resource_limits": True,
            "ci_test_gate": True,
            "structured_request_telemetry": True,
            "signed_image_digest_required": True,
        },
        "approval_contract": {
            "state": "previewed",
            "policy_evaluation_required": True,
            "human_approval_required": True,
            "external_creation_implemented": False,
            "execution_endpoint": None,
        },
        "output_type": "deterministic_repository_preview",
        "action_capability": False,
    }
