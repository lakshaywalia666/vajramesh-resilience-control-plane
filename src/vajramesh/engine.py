from __future__ import annotations

from collections import defaultdict
from typing import Any

from .models import ActionRequest, Event, PolicyDecision


SIGNAL_WEIGHTS = {
    "runtime.unexpected_process": 0.95,
    "security.secret_access": 0.90,
    "network.suspicious_outbound": 0.85,
    "deployment.changed": 0.72,
    "identity.permission_denied": 0.68,
    "resource.cpu_saturation": 0.55,
    "database.latency_high": 0.46,
    "slo.breached": 0.35,
    "metric.error_rate_high": 0.32,
}


class IncidentEngine:
    def correlation_key(self, event: Event) -> str:
        explicit = event.attributes.get("correlation_key")
        return str(explicit) if explicit else f"{event.cluster}:{event.namespace}:{event.service}"

    def title(self, event: Event) -> str:
        return f"{event.service}: {event.event_type.replace('_', ' ').replace('.', ' ')}"

    def severity(self, event: Event) -> str:
        if event.event_type.startswith(("security.", "runtime.")):
            return "high"
        if event.event_type in {"slo.breached", "database.latency_high"}:
            return "medium"
        return "low"


class RootCauseRanker:
    """Explainable baseline that future statistical/model rankers must beat."""

    def rank(self, events: list[dict[str, Any]]) -> list[dict[str, Any]]:
        by_service: dict[str, dict[str, Any]] = defaultdict(
            lambda: {
                "score": 0.0,
                "evidence": [],
                "first_timestamp": "9999",
                "verified_identities": set(),
            }
        )
        for event in events:
            weight = SIGNAL_WEIGHTS.get(event["event_type"], 0.15)
            item = by_service[event["service"]]
            item["score"] = max(item["score"], weight)
            item["score"] += min(0.12, 0.03 * len(item["evidence"]))
            item["evidence"].append(event["event_id"])
            item["first_timestamp"] = min(item["first_timestamp"], event["timestamp"])
            attributes = event.get("attributes", {})
            if (
                event.get("workload_identity")
                and isinstance(attributes, dict)
                and attributes.get("identity_verified") is True
                and attributes.get("identity_verifier") == "kubernetes-api"
            ):
                item["verified_identities"].add(event["workload_identity"])

        if not by_service:
            return []
        earliest = min(value["first_timestamp"] for value in by_service.values())
        ranked = []
        for service, value in by_service.items():
            temporal_bonus = 0.04 if value["first_timestamp"] == earliest else 0.0
            identity_bonus = 0.05 if value["verified_identities"] else 0.0
            explanation = "Ranked from signal specificity, repeated evidence, and temporal precedence."
            if identity_bonus:
                explanation += " A Kubernetes-verified SPIFFE workload identity strengthened attribution."
            ranked.append(
                {
                    "candidate": service,
                    "score": round(
                        min(0.99, value["score"] + temporal_bonus + identity_bonus), 2
                    ),
                    "evidence": value["evidence"],
                    "explanation": explanation,
                }
            )
        return sorted(ranked, key=lambda item: (-item["score"], item["candidate"]))[:5]


class PolicyEngine:
    ALLOWED_ACTIONS = {
        "gitops_rollback": "medium",
        "isolate_workload": "high",
        "rotate_secret": "high",
        "scale_workload": "medium",
        "apply_network_policy": "high",
    }
    PROHIBITED_ACTIONS = {
        "run_shell",
        "kubectl",
        "delete_cluster",
        "disable_audit",
        "exfiltrate_data",
    }

    def evaluate(self, request: ActionRequest, incident_status: str) -> PolicyDecision:
        if request.requested_action in self.PROHIBITED_ACTIONS:
            return PolicyDecision(
                verdict="denied",
                risk="prohibited",
                reasons=["direct or destructive execution is prohibited"],
                approval_required=False,
            )
        risk = self.ALLOWED_ACTIONS.get(request.requested_action)
        if risk is None:
            return PolicyDecision(
                verdict="denied",
                risk="prohibited",
                reasons=["action is not present in the capability allowlist"],
                approval_required=False,
            )
        reasons = []
        if incident_status != "investigating":
            reasons.append(f"incident state {incident_status} cannot accept a new remediation")
        if request.confidence < 0.60:
            reasons.append("confidence is below the 0.60 minimum")
        if not request.evidence:
            reasons.append("at least one evidence reference is required")
        if reasons:
            return PolicyDecision("denied", risk, reasons, False)
        return PolicyDecision(
            verdict="requires_approval",
            risk=risk,
            reasons=["mutating actions require a human approver and GitOps workflow"],
            approval_required=True,
        )
