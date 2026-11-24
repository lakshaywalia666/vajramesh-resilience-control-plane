from __future__ import annotations

import copy
import tempfile
import unittest
from pathlib import Path

from vajramesh.golden_path_policy import evaluate_golden_path
from vajramesh.service import VajraMeshService
from vajramesh.store import Store


def request(namespace: str = "commerce") -> dict:
    return {
        "service_id": "orders-api",
        "owner": "Commerce Platform",
        "description": "Processes validated customer order requests.",
        "namespace": namespace,
        "tier": 1,
        "data_classification": "confidential",
        "slo_target": 99.9,
    }


class GoldenPathWorkflowTest(unittest.TestCase):
    def setUp(self) -> None:
        self.store = Store(":memory:")
        self.service = VajraMeshService(self.store)

    def tearDown(self) -> None:
        self.store.close()

    def create(self) -> dict:
        return self.service.create_golden_path_request(request())

    def approve(self) -> dict:
        created = self.create()
        reviewed = self.service.evaluate_golden_path_request(created["request_id"])
        return self.service.approve_golden_path_request(
            created["request_id"],
            {
                "reviewer": "Lakshay Walia",
                "manifest_sha256": reviewed["manifest_sha256"],
            },
        )

    def test_request_persists_the_exact_preview_with_bounded_audit(self) -> None:
        created = self.create()

        self.assertTrue(created["request_id"].startswith("gpr_"))
        self.assertEqual("previewed", created["status"])
        self.assertEqual(created["manifest_sha256"], created["preview"]["manifest_sha256"])
        self.assertEqual(14, created["preview"]["file_count"])
        self.assertGreater(created["expires_at"], created["created_at"])
        audit = self.store.audit_records()[-1]
        self.assertEqual("golden_path.requested", audit["action"])
        self.assertNotIn(request()["description"], str(audit))

    def test_valid_policy_requires_human_approval_and_is_single_use(self) -> None:
        created = self.create()
        reviewed = self.service.evaluate_golden_path_request(created["request_id"])

        self.assertEqual("awaiting_approval", reviewed["status"])
        self.assertEqual("requires_approval", reviewed["policy_decision"]["verdict"])
        self.assertTrue(reviewed["policy_decision"]["approval_required"])
        with self.assertRaisesRegex(ValueError, "cannot evaluate"):
            self.service.evaluate_golden_path_request(created["request_id"])

    def test_reserved_namespace_is_denied(self) -> None:
        created = self.service.create_golden_path_request(request("kube-system"))
        reviewed = self.service.evaluate_golden_path_request(created["request_id"])

        self.assertEqual("denied", reviewed["status"])
        self.assertEqual("prohibited", reviewed["policy_decision"]["risk"])
        self.assertFalse(reviewed["policy_decision"]["approval_required"])

    def test_policy_fails_closed_for_tampered_content_controls_and_paths(self) -> None:
        created = self.create()
        variants = []
        content = copy.deepcopy(created["preview"])
        content["files"][0]["content"] += "tampered"
        variants.append(content)
        controls = copy.deepcopy(created["preview"])
        controls["controls"]["non_root_container"] = False
        variants.append(controls)
        path = copy.deepcopy(created["preview"])
        path["files"][0]["path"] = "../escape"
        variants.append(path)

        for value in variants:
            with self.subTest():
                decision = evaluate_golden_path(value)
                self.assertEqual("denied", decision.verdict)
                self.assertEqual("prohibited", decision.risk)

    def test_approval_is_bound_to_exact_digest_and_cannot_be_replayed(self) -> None:
        created = self.create()
        reviewed = self.service.evaluate_golden_path_request(created["request_id"])
        with self.assertRaisesRegex(ValueError, "does not match"):
            self.service.approve_golden_path_request(
                created["request_id"],
                {"reviewer": "Lakshay Walia", "manifest_sha256": "0" * 64},
            )

        approved = self.service.approve_golden_path_request(
            created["request_id"],
            {
                "reviewer": "Lakshay Walia",
                "manifest_sha256": reviewed["manifest_sha256"],
            },
        )
        self.assertEqual("approved", approved["status"])
        self.assertEqual("Lakshay Walia", approved["approved_by"])
        with self.assertRaisesRegex(ValueError, "cannot approve"):
            self.service.approve_golden_path_request(
                created["request_id"],
                {
                    "reviewer": "Lakshay Walia",
                    "manifest_sha256": reviewed["manifest_sha256"],
                },
            )

    def test_expiry_blocks_policy_approval_and_export(self) -> None:
        for transition in ("policy", "approval", "export"):
            with self.subTest(transition=transition):
                created = self.create()
                if transition in {"approval", "export"}:
                    self.service.evaluate_golden_path_request(created["request_id"])
                if transition == "export":
                    self.service.approve_golden_path_request(
                        created["request_id"],
                        {
                            "reviewer": "Lakshay Walia",
                            "manifest_sha256": created["manifest_sha256"],
                        },
                    )
                self.store.connection.execute(
                    "UPDATE golden_path_requests SET expires_at = ? WHERE request_id = ?",
                    ("2000-01-01T00:00:00Z", created["request_id"]),
                )
                self.store.connection.commit()
                method = {
                    "policy": lambda: self.service.evaluate_golden_path_request(created["request_id"]),
                    "approval": lambda: self.service.approve_golden_path_request(
                        created["request_id"],
                        {
                            "reviewer": "Lakshay Walia",
                            "manifest_sha256": created["manifest_sha256"],
                        },
                    ),
                    "export": lambda: self.service.export_golden_path_request(created["request_id"]),
                }[transition]
                with self.assertRaisesRegex(ValueError, "expired"):
                    method()
                self.assertEqual(
                    "expired",
                    self.store.golden_path_request(created["request_id"])["status"],
                )

    def test_approved_export_is_the_immutable_preview_and_remains_non_executable(self) -> None:
        created = self.create()
        with self.assertRaisesRegex(ValueError, "approved"):
            self.service.export_golden_path_request(created["request_id"])
        self.service.evaluate_golden_path_request(created["request_id"])
        self.service.approve_golden_path_request(
            created["request_id"],
            {"reviewer": "Lakshay Walia", "manifest_sha256": created["manifest_sha256"]},
        )

        exported = self.service.export_golden_path_request(created["request_id"])
        self.assertEqual(created["preview"], exported["preview"])
        self.assertEqual(created["manifest_sha256"], exported["manifest_sha256"])
        self.assertFalse(exported["action_capability"])
        self.assertFalse(exported["external_creation_implemented"])
        self.assertEqual(1, self.store.golden_path_request(created["request_id"])["export_count"])

    def test_golden_path_requests_survive_verified_backup_restore(self) -> None:
        approved = self.approve()
        with tempfile.TemporaryDirectory() as directory:
            backup = Path(directory) / "backup.db"
            restored = Path(directory) / "restored.db"
            summary = self.store.backup_to(backup)
            verification = Store.verify_restore(backup, restored)

        self.assertEqual(1, summary["tables"]["golden_path_requests"])
        self.assertTrue(verification["equivalent"])
        self.assertEqual("approved", approved["status"])


if __name__ == "__main__":
    unittest.main()
