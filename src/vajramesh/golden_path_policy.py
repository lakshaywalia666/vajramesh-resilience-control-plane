from __future__ import annotations

import hashlib
import json
from typing import Any

from .golden_path import TEMPLATE_ID, TEMPLATE_VERSION
from .models import PolicyDecision


REQUIRED_CONTROLS = {
    "dependency_free_runtime",
    "non_root_container",
    "read_only_root_filesystem",
    "default_deny_network_intent",
    "health_and_readiness_probes",
    "resource_limits",
    "ci_test_gate",
    "structured_request_telemetry",
    "signed_image_digest_required",
}
RESERVED_NAMESPACES = {
    "argocd",
    "falco",
    "kube-node-lease",
    "kube-public",
    "kube-system",
    "spire-server",
    "spire-system",
    "vajramesh-system",
}


def _manifest_digest(files: list[dict[str, Any]]) -> str:
    identity = json.dumps(
        [{"path": item["path"], "sha256": item["sha256"]} for item in files],
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(identity).hexdigest()


def evaluate_golden_path(preview: dict[str, Any]) -> PolicyDecision:
    """Evaluate an immutable repository preview and fail closed on malformed input."""
    try:
        if preview.get("template_id") != TEMPLATE_ID:
            raise ValueError("unrecognized template identity")
        if preview.get("template_version") != TEMPLATE_VERSION:
            raise ValueError("unrecognized template version")
        request = preview["request"]
        namespace = request["namespace"]
        if namespace in RESERVED_NAMESPACES:
            return PolicyDecision(
                "denied",
                "prohibited",
                [f"namespace {namespace} is reserved for platform workloads"],
                False,
            )
        controls = preview["controls"]
        missing = sorted(REQUIRED_CONTROLS - set(controls))
        disabled = sorted(key for key in REQUIRED_CONTROLS if controls.get(key) is not True)
        if missing or disabled:
            raise ValueError("required platform controls are missing or disabled")
        files = preview["files"]
        if not isinstance(files, list) or not files:
            raise ValueError("preview contains no files")
        paths: set[str] = set()
        deployment = None
        for item in files:
            path = item["path"]
            content = item["content"]
            if (
                not isinstance(path, str)
                or not path
                or path.startswith(("/", "\\"))
                or "\\" in path
                or ".." in path.split("/")
                or path in paths
            ):
                raise ValueError("preview contains an unsafe or duplicate file path")
            if not isinstance(content, str):
                raise ValueError("preview file content must be text")
            encoded = content.encode("utf-8")
            if item.get("bytes") != len(encoded):
                raise ValueError("preview file byte count does not match content")
            if item.get("sha256") != hashlib.sha256(encoded).hexdigest():
                raise ValueError("preview file digest does not match content")
            paths.add(path)
            if path == "deploy/deployment.yaml":
                deployment = content
        if preview.get("file_count") != len(files):
            raise ValueError("preview file count is inconsistent")
        if preview.get("manifest_sha256") != _manifest_digest(files):
            raise ValueError("preview manifest digest is inconsistent")
        if not deployment or "image: REPLACE_WITH_SIGNED_IMAGE_DIGEST" not in deployment:
            raise ValueError("deployment does not require a signed image digest")
        return PolicyDecision(
            "requires_approval",
            "medium",
            [
                "deterministic template identity and file digests verified",
                "mandatory workload security controls verified",
                "exact manifest digest requires a named human reviewer",
            ],
            True,
        )
    except (KeyError, TypeError, ValueError):
        return PolicyDecision(
            "denied",
            "prohibited",
            ["preview integrity or required policy evidence could not be verified"],
            False,
        )
