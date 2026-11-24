from __future__ import annotations

import json
import os
import ssl
from pathlib import Path
from typing import Any
from urllib.parse import quote
from urllib.request import Request, urlopen

from .mapping import AlertRejected, PodIdentity


class KubernetesPodResolver:
    def __init__(
        self,
        token_path: str = "/var/run/secrets/kubernetes.io/serviceaccount/token",
        ca_path: str = "/var/run/secrets/kubernetes.io/serviceaccount/ca.crt",
        timeout: float = 3.0,
    ) -> None:
        host = os.getenv("KUBERNETES_SERVICE_HOST", "kubernetes.default.svc")
        port = os.getenv("KUBERNETES_SERVICE_PORT_HTTPS", "443")
        self.base_url = f"https://{host}:{port}"
        self.token_path = Path(token_path)
        self.context = ssl.create_default_context(cafile=ca_path)
        self.timeout = timeout

    def resolve(self, namespace: str, pod_name: str, expected_uid: str) -> PodIdentity:
        token = self.token_path.read_text(encoding="utf-8").strip()
        url = (
            f"{self.base_url}/api/v1/namespaces/{quote(namespace, safe='')}/pods/"
            f"{quote(pod_name, safe='')}"
        )
        request = Request(url, headers={"Authorization": f"Bearer {token}"})
        try:
            with urlopen(request, context=self.context, timeout=self.timeout) as response:
                value = json.load(response)
        except Exception as exc:
            raise AlertRejected("Kubernetes workload verification failed") from exc
        if not isinstance(value, dict):
            raise AlertRejected("Kubernetes returned an invalid pod document")

        metadata = value.get("metadata", {})
        spec = value.get("spec", {})
        if not isinstance(metadata, dict) or not isinstance(spec, dict):
            raise AlertRejected("Kubernetes pod metadata is incomplete")
        uid = str(metadata.get("uid", ""))
        if uid != expected_uid:
            raise AlertRejected("Falco pod UID does not match the Kubernetes workload")
        labels = metadata.get("labels", {})
        if not isinstance(labels, dict):
            labels = {}
        service = str(labels.get("app.kubernetes.io/name") or metadata.get("name") or "")
        return PodIdentity(
            uid=uid,
            service_account=str(spec.get("serviceAccountName", "")),
            service=service,
        )
