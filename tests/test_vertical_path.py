from __future__ import annotations

import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from vajramesh.models import utc_now
from vajramesh.service import VajraMeshService, demo_events
from vajramesh.store import Store


class VerticalPathTest(unittest.TestCase):
    def setUp(self) -> None:
        self.store = Store(":memory:")
        self.service = VajraMeshService(self.store)

    def tearDown(self) -> None:
        self.store.close()

    def test_demo_completes_with_security_signal_as_root_cause(self) -> None:
        result = self.service.run_demo()
        incident = result["incident"]

        self.assertEqual("verified", incident["status"])
        self.assertEqual("ai-recommendation-service", incident["hypotheses"][0]["candidate"])
        self.assertEqual("verified", result["remediation"]["status"])
        self.assertTrue(result["remediation"]["gitops_branch"].startswith("remediation/"))
        actions = [record["action"] for record in self.store.audit_records()]
        self.assertEqual(
            [
                "incident.created",
                "remediation.requested",
                "remediation.approved",
                "remediation.verified",
            ],
            actions,
        )

    def test_unknown_and_direct_actions_are_denied(self) -> None:
        result = self.service.ingest(demo_events("policy-test")[0])
        incident = self.store.get_incident(result["incident_id"])
        assert incident is not None
        remediation = self.service.request_remediation(
            incident["incident_id"],
            {
                "agent": "untrusted-agent",
                "requested_action": "run_shell",
                "target": "vajrarange/pod",
                "evidence": [incident["events"][0]["event_id"]],
                "confidence": 0.99,
            },
        )
        self.assertEqual("denied", remediation["status"])
        self.assertEqual("prohibited", remediation["decision"]["risk"])

    def test_evidence_must_belong_to_incident(self) -> None:
        result = self.service.ingest(demo_events("evidence-test")[0])
        with self.assertRaisesRegex(ValueError, "not linked"):
            self.service.request_remediation(
                result["incident_id"],
                {
                    "agent": "remediation-agent",
                    "requested_action": "gitops_rollback",
                    "target": "vajrarange/service",
                    "evidence": ["evt_from_another_incident"],
                    "confidence": 0.9,
                },
            )

    def test_event_validation_rejects_missing_fields(self) -> None:
        with self.assertRaisesRegex(ValueError, "missing required"):
            self.service.ingest({"timestamp": utc_now()})

    def test_approval_cannot_be_replayed(self) -> None:
        result = self.service.run_demo()
        remediation_id = result["remediation"]["remediation_id"]
        with self.assertRaisesRegex(ValueError, "cannot approve"):
            self.store.approve_remediation(remediation_id, "second-approver")

    def test_duplicate_event_is_idempotent(self) -> None:
        event = demo_events("duplicate-test")[0]
        event["event_id"] = "evt_deterministic_duplicate"
        first = self.service.ingest(event)
        second = self.service.ingest(event)

        self.assertFalse(first["duplicate"])
        self.assertTrue(second["duplicate"])
        self.assertEqual(first["incident_id"], second["incident_id"])
        incident = self.store.get_incident(first["incident_id"])
        assert incident is not None
        self.assertEqual(1, len(incident["events"]))

    def test_verified_workload_identity_strengthens_runtime_attribution(self) -> None:
        event = demo_events("identity-ranking")[1]
        event["event_id"] = "evt_verified_identity"
        event["workload_identity"] = (
            "spiffe://vajramesh.local/ns/vajrarange/sa/ai-recommendation-service"
        )
        event["attributes"]["identity_verified"] = True
        event["attributes"]["identity_verifier"] = "kubernetes-api"
        hypothesis = self.service.ranker.rank([event])[0]
        self.assertEqual("ai-recommendation-service", hypothesis["candidate"])
        self.assertEqual(0.99, hypothesis["score"])
        self.assertIn("verified SPIFFE workload identity", hypothesis["explanation"])

        unverified = {**event, "attributes": dict(event["attributes"])}
        unverified["attributes"].pop("identity_verifier")
        unverified_hypothesis = self.service.ranker.rank([unverified])[0]
        self.assertEqual(0.94, unverified_hypothesis["score"])
        self.assertNotIn("verified SPIFFE workload identity", unverified_hypothesis["explanation"])

    def test_concurrent_ingestion_serializes_sqlite_transactions(self) -> None:
        events = demo_events("concurrent-collector-batch")
        for index, event in enumerate(events):
            event["event_id"] = f"evt_concurrent_{index}"

        with ThreadPoolExecutor(max_workers=len(events)) as executor:
            results = list(executor.map(self.service.ingest, events))

        incident_ids = {result["incident_id"] for result in results}
        self.assertEqual(1, len(incident_ids))
        incident = self.store.get_incident(results[0]["incident_id"])
        assert incident is not None
        self.assertEqual(len(events), len(incident["events"]))

    def test_backup_restores_to_an_equivalent_isolated_database(self) -> None:
        self.service.run_demo()
        with TemporaryDirectory() as directory:
            backup = Path(directory) / "snapshot.db"
            restored = Path(directory) / "restored.db"

            snapshot = self.store.backup_to(backup)
            self.service.ingest(demo_events("after-snapshot")[0])
            verification = Store.verify_restore(backup, restored)
            live_event_count = sum(
                len(self.store.get_incident(item["incident_id"])["events"])
                for item in self.store.list_incidents()
            )

            self.assertEqual("ok", snapshot["integrity"])
            self.assertTrue(verification["equivalent"])
            self.assertEqual(
                snapshot["tables"], verification["restored"]["tables"]
            )
            self.assertEqual(
                verification["restored"]["tables"]["events"] + 1,
                live_event_count,
            )


if __name__ == "__main__":
    unittest.main()
