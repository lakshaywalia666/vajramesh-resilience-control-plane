from __future__ import annotations

import json
import os
from typing import Protocol
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .engine import PolicyEngine
from .models import ActionRequest, PolicyDecision


class PolicyEvaluator(Protocol):
    def evaluate(self, request: ActionRequest, incident_status: str) -> PolicyDecision: ...


class OpaPolicyAdapter:
    """Evaluate remediation requests through OPA and fail closed on any adapter error."""

    def __init__(self, endpoint: str, timeout_seconds: float = 2.0) -> None:
        if not endpoint.startswith(("http://", "https://")):
            raise ValueError("OPA endpoint must use http or https")
        self.endpoint = endpoint
        self.timeout_seconds = timeout_seconds

    def evaluate(self, request: ActionRequest, incident_status: str) -> PolicyDecision:
        payload = {
            "input": {
                "request": {
                    "agent": request.agent,
                    "requested_action": request.requested_action,
                    "target": request.target,
                    "target_revision": request.target_revision,
                    "evidence": request.evidence,
                    "confidence": request.confidence,
                },
                "incident_status": incident_status,
            }
        }
        http_request = Request(
            self.endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(http_request, timeout=self.timeout_seconds) as response:
                body = json.load(response)
            result = body["result"]
            verdict = result["verdict"]
            risk = result["risk"]
            reasons = result["reasons"]
            approval_required = result["approval_required"]
            if verdict not in {"denied", "requires_approval"}:
                raise ValueError("unexpected policy verdict")
            if not isinstance(risk, str) or not risk:
                raise ValueError("policy risk must be a non-empty string")
            if not isinstance(reasons, list) or not reasons or not all(
                isinstance(reason, str) and reason for reason in reasons
            ):
                raise ValueError("policy reasons must be a non-empty string list")
            if not isinstance(approval_required, bool):
                raise ValueError("approval_required must be a boolean")
            if approval_required != (verdict == "requires_approval"):
                raise ValueError("policy approval flag conflicts with verdict")
            return PolicyDecision(verdict, risk, reasons, approval_required)
        except (HTTPError, URLError, TimeoutError, OSError, KeyError, TypeError, ValueError, json.JSONDecodeError):
            return PolicyDecision(
                verdict="denied",
                risk="prohibited",
                reasons=["OPA policy decision unavailable or invalid; request denied"],
                approval_required=False,
            )


def policy_from_environment() -> PolicyEvaluator:
    endpoint = os.getenv("VAJRAMESH_OPA_URL", "").strip()
    return OpaPolicyAdapter(endpoint) if endpoint else PolicyEngine()
