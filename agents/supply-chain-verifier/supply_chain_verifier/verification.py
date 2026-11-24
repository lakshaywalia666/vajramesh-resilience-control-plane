from __future__ import annotations

import hashlib
import json
import re
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any, Callable


SHA256_DIGEST = re.compile(r"^sha256:[0-9a-f]{64}$")
SHA256_HEX = re.compile(r"^[0-9a-f]{64}$")
GIT_COMMIT = re.compile(r"^[0-9a-f]{40}$")


class VerificationError(ValueError):
    """Evidence is malformed, untrusted, or does not match the deployed image."""


def _read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise VerificationError(f"invalid JSON evidence file: {path.name}") from exc
    if not isinstance(value, dict):
        raise VerificationError(f"JSON evidence must be an object: {path.name}")
    return value


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    try:
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
    except OSError as exc:
        raise VerificationError(f"unable to read evidence file: {path.name}") from exc
    return digest.hexdigest()


def _canonical_text_sha256(path: Path) -> str:
    try:
        value = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise VerificationError(f"unable to read evidence file: {path.name}") from exc
    canonical = value.replace("\r\n", "\n").replace("\r", "\n")
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _required_object(value: dict[str, Any], key: str) -> dict[str, Any]:
    nested = value.get(key)
    if not isinstance(nested, dict):
        raise VerificationError(f"{key} must be an object")
    return nested


def _required_string(value: dict[str, Any], key: str) -> str:
    result = value.get(key)
    if not isinstance(result, str) or not result.strip():
        raise VerificationError(f"{key} must be a non-empty string")
    return result


def _validate_attestation(attestation: dict[str, Any], sbom_path: Path) -> None:
    if attestation.get("schemaVersion") != "1.0":
        raise VerificationError("unsupported evidence schemaVersion")
    if attestation.get("evidenceType") != "https://vajramesh.dev/evidence/supply-chain/v1":
        raise VerificationError("unsupported evidenceType")
    try:
        datetime.fromisoformat(_required_string(attestation, "generatedAt").replace("Z", "+00:00"))
    except ValueError as exc:
        raise VerificationError("generatedAt must be ISO-8601") from exc

    subject = _required_object(attestation, "subject")
    for field in ("name", "imageTag", "namespace", "service", "serviceAccount"):
        _required_string(subject, field)
    for field in ("imageBuildDigest", "imageRuntimeDigest"):
        if not SHA256_DIGEST.fullmatch(_required_string(subject, field)):
            raise VerificationError(f"subject.{field} must be a SHA-256 digest")

    sbom = _required_object(attestation, "sbom")
    if sbom.get("format") != "spdx-json":
        raise VerificationError("sbom.format must be spdx-json")
    if _required_string(sbom, "file") != sbom_path.name:
        raise VerificationError("sbom.file must match the supplied SBOM basename")
    if not SHA256_HEX.fullmatch(_required_string(sbom, "sha256")):
        raise VerificationError("sbom.sha256 must be lowercase SHA-256")
    package_count = sbom.get("packageCount")
    if not isinstance(package_count, int) or isinstance(package_count, bool) or package_count < 0:
        raise VerificationError("sbom.packageCount must be a non-negative integer")
    tool = _required_object(sbom, "tool")
    if tool.get("name") != "syft":
        raise VerificationError("sbom.tool.name must be syft")
    _required_string(tool, "version")

    build = _required_object(attestation, "build")
    _required_string(build, "sourceRepository")
    if not GIT_COMMIT.fullmatch(_required_string(build, "commit")):
        raise VerificationError("build.commit must be a full Git commit")

    signature = _required_object(attestation, "signature")
    if signature.get("format") != "sigstore-bundle":
        raise VerificationError("signature.format must be sigstore-bundle")
    if signature.get("verifier") != "cosign-key":
        raise VerificationError("signature.verifier must be cosign-key")
    if not SHA256_HEX.fullmatch(_required_string(signature, "publicKeySha256")):
        raise VerificationError("signature.publicKeySha256 must be lowercase SHA-256")


def _verify_cosign(
    cosign_path: Path,
    public_key_path: Path,
    bundle_path: Path,
    attestation_path: Path,
    runner: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    try:
        result = runner(
            [
                str(cosign_path),
                "verify-blob",
                "--key",
                str(public_key_path),
                "--bundle",
                str(bundle_path),
                str(attestation_path),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as exc:
        raise VerificationError("Cosign verifier could not be executed") from exc
    if result.returncode != 0:
        raise VerificationError("Cosign signature verification failed")


def verify_evidence(
    *,
    attestation_path: Path,
    sbom_path: Path,
    bundle_path: Path,
    public_key_path: Path,
    cosign_path: Path,
    live_digest: str | None = None,
    runner: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
) -> dict[str, Any]:
    for path in (attestation_path, sbom_path, bundle_path, public_key_path, cosign_path):
        if not path.is_file():
            raise VerificationError(f"required evidence file is missing: {path.name}")

    attestation = _read_json(attestation_path)
    _validate_attestation(attestation, sbom_path)
    subject = _required_object(attestation, "subject")
    sbom = _required_object(attestation, "sbom")
    signature = _required_object(attestation, "signature")

    if _sha256(sbom_path) != sbom["sha256"]:
        raise VerificationError("SBOM digest does not match the signed attestation")
    if _canonical_text_sha256(public_key_path) != signature["publicKeySha256"]:
        raise VerificationError("public key digest does not match the signed attestation")

    sbom_value = _read_json(sbom_path)
    if not str(sbom_value.get("spdxVersion", "")).startswith("SPDX-2."):
        raise VerificationError("SBOM is not an SPDX JSON document")
    packages = sbom_value.get("packages")
    if not isinstance(packages, list) or len(packages) != sbom["packageCount"]:
        raise VerificationError("SBOM package count does not match the signed attestation")

    expected_digest = subject["imageRuntimeDigest"]
    if live_digest is not None:
        if not SHA256_DIGEST.fullmatch(live_digest):
            raise VerificationError("live image ID must be a SHA-256 digest")
        if live_digest != expected_digest:
            raise VerificationError("live image ID does not match the signed attestation")

    _verify_cosign(cosign_path, public_key_path, bundle_path, attestation_path, runner)

    event_hash = hashlib.sha256(attestation_path.read_bytes()).hexdigest()[:20]
    return {
        "timestamp": attestation["generatedAt"],
        "cluster": "gateway-lab",
        "namespace": subject["namespace"],
        "service": subject["service"],
        "event_type": "deployment.attested",
        "source": "supply-chain-verifier",
        "event_id": f"evt_supply_{event_hash}",
        "commit": attestation["build"]["commit"],
        "image_digest": expected_digest,
        "attributes": {
            "correlation_key": f"supply-chain:{expected_digest}",
            "signature_verified": True,
            "signature_verifier": "cosign-key",
            "sbom_verified": True,
            "sbom_format": "spdx-json",
            "sbom_sha256": sbom["sha256"],
            "package_count": sbom["packageCount"],
            "image_build_digest": subject["imageBuildDigest"],
        },
    }
