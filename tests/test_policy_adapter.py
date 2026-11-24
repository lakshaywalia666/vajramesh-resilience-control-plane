from __future__ import annotations

import io
import json
import unittest
from unittest.mock import patch
from urllib.error import URLError

from vajramesh.models import ActionRequest
from vajramesh.policy import OpaPolicyAdapter


class PolicyResponse(io.BytesIO):
    def __enter__(self) -> "PolicyResponse":
        return self

    def __exit__(self, *args: object) -> None:
        self.close()


class OpaPolicyAdapterTest(unittest.TestCase):
    def setUp(self) -> None:
        self.adapter = OpaPolicyAdapter(
            "http://vajramesh-opa:8181/v1/data/vajramesh/remediation/decision"
        )
        self.request = ActionRequest(
            agent="remediation-agent",
            requested_action="gitops_rollback",
            target="vajrarange/payment-service",
            target_revision="last-known-good",
            evidence=["evt_123"],
            confidence=0.91,
        )

    @patch("vajramesh.policy.urlopen")
    def test_valid_opa_decision_requires_approval(self, open_mock: object) -> None:
        response = {
            "result": {
                "verdict": "requires_approval",
                "risk": "medium",
                "reasons": ["mutating actions require a human approver and GitOps workflow"],
                "approval_required": True,
            }
        }
        open_mock.return_value = PolicyResponse(json.dumps(response).encode("utf-8"))

        decision = self.adapter.evaluate(self.request, "investigating")

        self.assertEqual("requires_approval", decision.verdict)
        self.assertTrue(decision.approval_required)
        sent_request = open_mock.call_args.args[0]
        sent_payload = json.loads(sent_request.data)
        self.assertEqual("gitops_rollback", sent_payload["input"]["request"]["requested_action"])
        self.assertEqual("investigating", sent_payload["input"]["incident_status"])

    @patch("vajramesh.policy.urlopen", side_effect=URLError("OPA unavailable"))
    def test_unavailable_opa_fails_closed(self, _open_mock: object) -> None:
        decision = self.adapter.evaluate(self.request, "investigating")

        self.assertEqual("denied", decision.verdict)
        self.assertEqual("prohibited", decision.risk)
        self.assertFalse(decision.approval_required)

    @patch("vajramesh.policy.urlopen")
    def test_malformed_opa_decision_fails_closed(self, open_mock: object) -> None:
        response = {
            "result": {
                "verdict": "allow",
                "risk": "medium",
                "reasons": [],
                "approval_required": True,
            }
        }
        open_mock.return_value = PolicyResponse(json.dumps(response).encode("utf-8"))

        decision = self.adapter.evaluate(self.request, "investigating")

        self.assertEqual("denied", decision.verdict)
        self.assertFalse(decision.approval_required)


if __name__ == "__main__":
    unittest.main()
