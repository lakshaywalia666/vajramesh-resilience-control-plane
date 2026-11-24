from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from vajramesh.service import VajraMeshService
from vajramesh.store import Store


def request() -> dict:
    return {
        "service_id": "orders-api",
        "owner": "Commerce Platform",
        "description": "Processes validated customer order requests.",
        "namespace": "commerce",
        "tier": 1,
        "data_classification": "confidential",
        "slo_target": 99.9,
    }


class GoldenPathTest(unittest.TestCase):
    def setUp(self) -> None:
        self.store = Store(":memory:")
        self.service = VajraMeshService(self.store)

    def tearDown(self) -> None:
        self.store.close()

    def test_preview_is_deterministic_hashed_and_non_executable(self) -> None:
        first = self.service.preview_python_api(request())
        second = self.service.preview_python_api(request())

        self.assertEqual(first, second)
        self.assertEqual("deterministic_repository_preview", first["output_type"])
        self.assertEqual(14, first["file_count"])
        self.assertFalse(first["action_capability"])
        self.assertFalse(first["approval_contract"]["external_creation_implemented"])
        self.assertIsNone(first["approval_contract"]["execution_endpoint"])
        identity = []
        for item in first["files"]:
            encoded = item["content"].encode("utf-8")
            self.assertEqual(len(encoded), item["bytes"])
            self.assertEqual(hashlib.sha256(encoded).hexdigest(), item["sha256"])
            identity.append({"path": item["path"], "sha256": item["sha256"]})
        canonical = json.dumps(identity, sort_keys=True, separators=(",", ":")).encode()
        self.assertEqual(hashlib.sha256(canonical).hexdigest(), first["manifest_sha256"])

    def test_preview_contains_the_complete_security_baseline(self) -> None:
        preview = self.service.preview_python_api(request())
        files = {item["path"]: item["content"] for item in preview["files"]}

        self.assertIn("USER app", files["Dockerfile"])
        self.assertIn("readOnlyRootFilesystem: true", files["deploy/deployment.yaml"])
        self.assertIn("allowPrivilegeEscalation: false", files["deploy/deployment.yaml"])
        self.assertIn("drop: [ALL]", files["deploy/deployment.yaml"])
        self.assertIn("automountServiceAccountToken: false", files["deploy/deployment.yaml"])
        self.assertIn("type: ClusterIP", files["deploy/service.yaml"])
        self.assertIn("policyTypes: [Ingress, Egress]", files["deploy/networkpolicy.yaml"])
        self.assertIn("platform.vajramesh.dev/ingress: allowed", files["deploy/networkpolicy.yaml"])
        self.assertIn("PYTHONPATH: src", files[".github/workflows/ci.yml"])
        self.assertIn('"event": "http.request"', files["src/orders_api/app.py"])
        self.assertIn('self.headers.get("traceparent"', files["src/orders_api/app.py"])
        self.assertIn("REPLACE_WITH_SIGNED_IMAGE_DIGEST", files["deploy/deployment.yaml"])
        self.assertTrue(all(preview["controls"].values()))

    def test_generated_application_tests_pass_without_dependencies(self) -> None:
        preview = self.service.preview_python_api(request())
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for item in preview["files"]:
                path = root / item["path"]
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(item["content"], encoding="utf-8")
            environment = {**os.environ, "PYTHONPATH": str(root / "src")}
            result = subprocess.run(
                [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
                cwd=root,
                env=environment,
                capture_output=True,
                text=True,
                timeout=15,
                check=False,
            )
        self.assertEqual(0, result.returncode, result.stdout + result.stderr)

    def test_invalid_or_unsafe_requests_fail_closed(self) -> None:
        invalid = [
            {**request(), "service_id": "../escape"},
            {**request(), "owner": "Team\nInjected"},
            {**request(), "description": "short"},
            {**request(), "namespace": "UPPER"},
            {**request(), "tier": True},
            {**request(), "data_classification": "secret"},
            {**request(), "slo_target": 101},
            {**request(), "unexpected": "field"},
        ]
        for value in invalid:
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    self.service.preview_python_api(value)

    def test_preview_audit_contains_only_bounded_metadata(self) -> None:
        preview = self.service.preview_python_api(request())
        record = self.store.audit_records()[-1]

        self.assertEqual("golden_path.previewed", record["action"])
        self.assertEqual("orders-api", record["subject"])
        self.assertEqual(preview["manifest_sha256"], record["detail"]["manifest_sha256"])
        serialized = json.dumps(record)
        self.assertNotIn(request()["description"], serialized)
        self.assertNotIn("Dockerfile", serialized)


if __name__ == "__main__":
    unittest.main()
