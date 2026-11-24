from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from supply_chain_verifier.verification import VerificationError, verify_evidence


class SupplyChainVerificationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.sbom = self.root / "payment.spdx.json"
        self.attestation = self.root / "payment.attestation.json"
        self.bundle = self.root / "payment.bundle.json"
        self.public_key = self.root / "supply-chain.pub"
        self.cosign = self.root / "cosign"
        self.sbom.write_text(
            json.dumps({"spdxVersion": "SPDX-2.3", "packages": [{"name": "payment"}]}),
            encoding="utf-8",
        )
        self.bundle.write_text("{}", encoding="utf-8")
        self.public_key.write_text("public\nkey\n", encoding="utf-8")
        self.cosign.write_text("binary", encoding="utf-8")
        self.runtime_digest = "sha256:" + "a" * 64
        self.value = {
            "schemaVersion": "1.0",
            "evidenceType": "https://vajramesh.dev/evidence/supply-chain/v1",
            "generatedAt": "2026-08-06T04:00:00Z",
            "subject": {
                "name": "vajramesh/payment-service",
                "imageTag": "0.5.0",
                "imageBuildDigest": "sha256:" + "b" * 64,
                "imageRuntimeDigest": self.runtime_digest,
                "namespace": "vajrarange",
                "service": "payment-service",
                "serviceAccount": "payment-service",
            },
            "sbom": {
                "format": "spdx-json",
                "file": self.sbom.name,
                "sha256": self._sha256(self.sbom),
                "packageCount": 1,
                "tool": {"name": "syft", "version": "1.50.0"},
            },
            "build": {
                "sourceRepository": "git@github.com:lakshaywalia666/VajraMesh.git",
                "commit": "c" * 40,
            },
            "signature": {
                "format": "sigstore-bundle",
                "verifier": "cosign-key",
                "publicKeySha256": self._canonical_text_sha256(self.public_key),
            },
        }
        self._write_attestation()

    def tearDown(self) -> None:
        self.temporary.cleanup()

    @staticmethod
    def _sha256(path: Path) -> str:
        import hashlib

        return hashlib.sha256(path.read_bytes()).hexdigest()

    @staticmethod
    def _canonical_text_sha256(path: Path) -> str:
        import hashlib

        value = path.read_text(encoding="utf-8")
        canonical = value.replace("\r\n", "\n").replace("\r", "\n")
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def _write_attestation(self) -> None:
        self.attestation.write_text(json.dumps(self.value), encoding="utf-8")

    @staticmethod
    def _successful_runner(*args: object, **kwargs: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(args=[], returncode=0, stdout="Verified OK", stderr="")

    def test_verified_evidence_becomes_a_canonical_event(self) -> None:
        event = verify_evidence(
            attestation_path=self.attestation,
            sbom_path=self.sbom,
            bundle_path=self.bundle,
            public_key_path=self.public_key,
            cosign_path=self.cosign,
            live_digest=self.runtime_digest,
            runner=self._successful_runner,
        )
        self.assertEqual(event["event_type"], "deployment.attested")
        self.assertEqual(event["image_digest"], self.runtime_digest)
        self.assertTrue(event["attributes"]["signature_verified"])
        self.assertTrue(event["attributes"]["sbom_verified"])

    def test_tampered_sbom_fails_closed(self) -> None:
        self.sbom.write_text("{}", encoding="utf-8")
        with self.assertRaisesRegex(VerificationError, "SBOM digest"):
            self._verify()

    def test_live_digest_mismatch_fails_closed(self) -> None:
        with self.assertRaisesRegex(VerificationError, "live image ID"):
            self._verify(live_digest="sha256:" + "d" * 64)

    def test_signature_failure_fails_closed(self) -> None:
        def failed_runner(*args: object, **kwargs: object) -> subprocess.CompletedProcess[str]:
            return subprocess.CompletedProcess(args=[], returncode=1, stdout="", stderr="bad signature")

        with self.assertRaisesRegex(VerificationError, "signature verification failed"):
            verify_evidence(
                attestation_path=self.attestation,
                sbom_path=self.sbom,
                bundle_path=self.bundle,
                public_key_path=self.public_key,
                cosign_path=self.cosign,
                runner=failed_runner,
            )

    def test_public_key_digest_is_portable_across_line_endings(self) -> None:
        self.public_key.write_bytes(b"public\r\nkey\r\n")
        event = self._verify()
        self.assertTrue(event["attributes"]["signature_verified"])

    def test_sbom_basename_must_match_signed_value(self) -> None:
        self.value["sbom"]["file"] = "../payment.spdx.json"
        self._write_attestation()
        with self.assertRaisesRegex(VerificationError, "SBOM basename"):
            self._verify()

    def _verify(self, live_digest: str | None = None) -> dict[str, object]:
        return verify_evidence(
            attestation_path=self.attestation,
            sbom_path=self.sbom,
            bundle_path=self.bundle,
            public_key_path=self.public_key,
            cosign_path=self.cosign,
            live_digest=live_digest,
            runner=self._successful_runner,
        )


if __name__ == "__main__":
    unittest.main()
