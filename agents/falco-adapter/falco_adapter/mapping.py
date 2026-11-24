from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Protocol


RULE = "VajraRange Sensitive File Read"
TARGET_NAMESPACE = "vajrarange"
TRUST_DOMAIN = "vajramesh.local"


class AlertRejected(ValueError):
    """Raised when an alert is outside the adapter's deliberately narrow scope."""


@dataclass(frozen=True)
class PodIdentity:
    uid: str
    service_account: str
    service: str


class PodResolver(Protocol):
    def resolve(self, namespace: str, pod_name: str, expected_uid: str) -> PodIdentity: ...


def _field(fields: dict[str, Any], name: str) -> str:
    value = fields.get(name)
    return str(value).strip() if value is not None else ""


def _timestamp(value: Any) -> str:
    if not value:
        return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError as exc:
        raise AlertRejected("Falco alert time must be ISO-8601") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def canonical_event(alert: dict[str, Any], resolver: PodResolver) -> dict[str, Any]:
    if alert.get("rule") != RULE:
        raise AlertRejected("Falco rule is not allowlisted")
    fields = alert.get("output_fields")
    if not isinstance(fields, dict):
        raise AlertRejected("Falco output_fields must be an object")

    namespace = _field(fields, "k8s.ns.name")
    pod_name = _field(fields, "k8s.pod.name")
    pod_uid = _field(fields, "k8s.pod.uid")
    if namespace != TARGET_NAMESPACE:
        raise AlertRejected("Falco alert is outside VajraRange")
    if not pod_name or not pod_uid:
        raise AlertRejected("Falco alert is missing pod identity fields")

    pod = resolver.resolve(namespace, pod_name, pod_uid)
    if pod.uid != pod_uid:
        raise AlertRejected("Falco pod UID does not match the Kubernetes workload")
    if not pod.service_account:
        raise AlertRejected("Kubernetes workload has no service account")

    spiffe_id = f"spiffe://{TRUST_DOMAIN}/ns/{namespace}/sa/{pod.service_account}"
    seed = "|".join(
        (
            RULE,
            pod.uid,
            _field(fields, "evt.num"),
            _field(fields, "fd.name"),
            str(alert.get("time", "")),
        )
    )
    event_id = "evt_falco_" + hashlib.sha256(seed.encode("utf-8")).hexdigest()[:20]
    return {
        "event_id": event_id,
        "timestamp": _timestamp(alert.get("time")),
        "cluster": "gateway",
        "namespace": namespace,
        "service": pod.service,
        "workload_identity": spiffe_id,
        "event_type": "security.secret_access",
        "source": "falco",
        "attributes": {
            "correlation_key": f"runtime:{namespace}:{pod.uid}",
            "identity_verified": True,
            "identity_verifier": "kubernetes-api",
            "falco_rule": RULE,
            "falco_priority": str(alert.get("priority", "Warning")),
            "pod_name": pod_name,
            "pod_uid": pod.uid,
            "process": _field(fields, "proc.name"),
            "file": _field(fields, "fd.name"),
        },
    }
