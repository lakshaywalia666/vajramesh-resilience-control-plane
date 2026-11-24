from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from vajramesh.retrieval import RunbookIndex
from vajramesh.service import VajraMeshService
from vajramesh.store import Store


PROJECT_ROOT = Path(__file__).parents[1]
RUNBOOKS = PROJECT_ROOT / "docs" / "runbooks"


def registration(**overrides: object) -> dict[str, object]:
    value: dict[str, object] = {
        "service_id": "payment-service",
        "name": "payment-service",
        "owner": "Payments Platform",
        "lifecycle": "production",
        "tier": 1,
        "data_classification": "confidential",
        "cluster": "gateway-lab",
        "namespace": "vajrarange",
        "repository": "https://github.com/lakshaywalia666/VajraMesh",
        "runbook": "docs/runbooks/m3-identity-runtime-evidence.md",
        "slo_target": 99.9,
    }
    value.update(overrides)
    return value


class ServiceCatalogTest(unittest.TestCase):
    def setUp(self) -> None:
        self.store = Store(":memory:")
        self.service = VajraMeshService(
            self.store, knowledge=RunbookIndex.from_directory(RUNBOOKS)
        )

    def tearDown(self) -> None:
        self.store.close()

    def test_registration_is_persisted_audited_and_metadata_only(self) -> None:
        created = self.service.register_catalog_service(registration())
        catalog = self.service.catalog_services()

        self.assertEqual("payment-service", created["service_id"])
        self.assertEqual(1, catalog["count"])
        self.assertEqual("metadata_only", catalog["registration_effect"])
        self.assertFalse(catalog["action_capability"])
        audit = self.store.audit_records()[-1]
        self.assertEqual("catalog.service_registered", audit["action"])
        self.assertEqual("developer-portal", audit["actor"])
        self.assertNotIn("repository", audit["detail"])

    def test_scorecard_joins_catalog_topology_identity_and_supply_chain_evidence(self) -> None:
        self.service.register_catalog_service(registration())
        self.service.ingest_topology(
            {
                "nodes": [
                    {
                        "node_id": "service:payment-service",
                        "kind": "service",
                        "name": "payment-service",
                        "cluster": "gateway-lab",
                        "namespace": "vajrarange",
                        "observed_at": "2026-08-06T10:00:00Z",
                    }
                ],
                "edges": [],
            }
        )
        self.service.ingest(
            {
                "event_id": "evt_catalog_attestation",
                "timestamp": "2026-08-06T10:01:00Z",
                "cluster": "gateway-lab",
                "namespace": "vajrarange",
                "service": "payment-service",
                "event_type": "deployment.attested",
                "source": "supply-chain-verifier",
                "workload_identity": "spiffe://vajramesh.local/ns/vajrarange/sa/payment-service",
                "attributes": {
                    "correlation_key": "catalog-evidence",
                    "identity_verified": True,
                },
            }
        )

        item = self.service.catalog_service("payment-service")

        self.assertEqual(100, item["scorecard"]["score"])
        self.assertEqual("gold", item["scorecard"]["status"])
        self.assertTrue(all(check["passed"] for check in item["scorecard"]["checks"]))
        self.assertTrue(item["operational_evidence"]["topology_observed"])
        self.assertTrue(item["operational_evidence"]["workload_identity_verified"])
        self.assertTrue(item["operational_evidence"]["signed_supply_chain"])

    def test_incomplete_metadata_becomes_a_visible_scorecard_gap(self) -> None:
        item = self.service.register_catalog_service(
            registration(repository=None, runbook=None, slo_target=None)
        )

        failed = {check["id"] for check in item["scorecard"]["checks"] if not check["passed"]}
        self.assertEqual(
            {"repository", "runbook", "slo", "topology", "identity", "supply_chain"},
            failed,
        )
        self.assertEqual("needs_attention", item["scorecard"]["status"])

    def test_registration_validation_and_duplicate_ids_fail_closed(self) -> None:
        invalid_values = (
            registration(repository="http://example.com/repo"),
            registration(tier=0),
            registration(slo_target=101),
            registration(runbook="../secret.md"),
            {**registration(), "unknown": True},
        )
        for value in invalid_values:
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    self.service.register_catalog_service(value)
        self.service.register_catalog_service(registration())
        with self.assertRaisesRegex(ValueError, "already registered"):
            self.service.register_catalog_service(registration())

    def test_catalog_is_included_in_verified_backups(self) -> None:
        self.service.register_catalog_service(registration())
        with tempfile.TemporaryDirectory() as directory:
            backup = Path(directory) / "catalog.db"
            restored = Path(directory) / "restored.db"
            summary = self.store.backup_to(backup)
            verification = Store.verify_restore(backup, restored)

        self.assertEqual(1, summary["tables"]["service_catalog"])
        self.assertTrue(verification["equivalent"])


if __name__ == "__main__":
    unittest.main()
