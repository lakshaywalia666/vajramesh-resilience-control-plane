from __future__ import annotations

import hashlib
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex[:12]}"


RESOURCE_ID = re.compile(r"^[a-z0-9][a-z0-9._:/-]{0,199}$")
TYPE_NAME = re.compile(r"^[a-z][a-z0-9._-]{0,63}$")
OWNER_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._@/-]{1,99}$")
GITHUB_REPOSITORY = re.compile(
    r"^https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/?$"
)
RUNBOOK_PATH = re.compile(r"^docs/runbooks/[a-z0-9][a-z0-9.-]*\.md$")
SAFE_DESCRIPTION = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 .,()_/@+-]{9,199}$")


def _validate_timestamp(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{field_name} must be a non-empty ISO-8601 timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{field_name} must be ISO-8601") from exc
    if parsed.tzinfo is None:
        raise ValueError(f"{field_name} must include a timezone")
    return parsed.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _validate_attributes(value: Any) -> dict[str, Any]:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ValueError("attributes must be an object")
    return value


@dataclass(frozen=True)
class Event:
    timestamp: str
    cluster: str
    namespace: str
    service: str
    event_type: str
    source: str
    event_id: str = field(default_factory=lambda: new_id("evt"))
    workload_identity: str | None = None
    trace_id: str | None = None
    commit: str | None = None
    image_digest: str | None = None
    attributes: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "Event":
        required = ("timestamp", "cluster", "namespace", "service", "event_type", "source")
        missing = [key for key in required if not value.get(key)]
        if missing:
            raise ValueError(f"missing required event fields: {', '.join(missing)}")
        try:
            datetime.fromisoformat(str(value["timestamp"]).replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("timestamp must be ISO-8601") from exc
        attributes = value.get("attributes", {})
        if not isinstance(attributes, dict):
            raise ValueError("attributes must be an object")
        allowed = {field.name for field in cls.__dataclass_fields__.values()}
        unknown = set(value) - allowed
        if unknown:
            raise ValueError(f"unknown event fields: {', '.join(sorted(unknown))}")
        return cls(**value)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ActionRequest:
    agent: str
    requested_action: str
    target: str
    evidence: list[str]
    confidence: float
    target_revision: str | None = None

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "ActionRequest":
        required = ("agent", "requested_action", "target", "evidence", "confidence")
        missing = [key for key in required if key not in value]
        if missing:
            raise ValueError(f"missing action fields: {', '.join(missing)}")
        allowed = {field.name for field in cls.__dataclass_fields__.values()}
        unknown = set(value) - allowed
        if unknown:
            raise ValueError(f"unknown action fields: {', '.join(sorted(unknown))}")
        if not isinstance(value["evidence"], list) or not value["evidence"]:
            raise ValueError("evidence must be a non-empty list")
        confidence = float(value["confidence"])
        if not 0 <= confidence <= 1:
            raise ValueError("confidence must be between 0 and 1")
        return cls(**{**value, "confidence": confidence})


@dataclass(frozen=True)
class ServiceRegistration:
    service_id: str
    name: str
    owner: str
    lifecycle: str
    tier: int
    data_classification: str
    cluster: str
    namespace: str
    repository: str | None = None
    runbook: str | None = None
    slo_target: float | None = None

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "ServiceRegistration":
        if not isinstance(value, dict):
            raise ValueError("service registration must be an object")
        required = (
            "service_id",
            "name",
            "owner",
            "lifecycle",
            "tier",
            "data_classification",
            "cluster",
            "namespace",
        )
        missing = [key for key in required if key not in value]
        if missing:
            raise ValueError(f"missing service fields: {', '.join(missing)}")
        allowed = {item.name for item in cls.__dataclass_fields__.values()}
        unknown = set(value) - allowed
        if unknown:
            raise ValueError(f"unknown service fields: {', '.join(sorted(unknown))}")
        service_id = value["service_id"]
        name = value["name"]
        owner = value["owner"]
        lifecycle = value["lifecycle"]
        tier = value["tier"]
        classification = value["data_classification"]
        cluster = value["cluster"]
        namespace = value["namespace"]
        if not isinstance(service_id, str) or not TYPE_NAME.fullmatch(service_id):
            raise ValueError("service_id must be a lowercase service identifier")
        if not isinstance(name, str) or not 2 <= len(name) <= 100:
            raise ValueError("name must contain between 2 and 100 characters")
        if not isinstance(owner, str) or not OWNER_NAME.fullmatch(owner):
            raise ValueError("owner must contain between 2 and 100 safe characters")
        if lifecycle not in {"experimental", "production", "deprecated"}:
            raise ValueError("lifecycle must be experimental, production, or deprecated")
        if isinstance(tier, bool) or not isinstance(tier, int) or not 1 <= tier <= 4:
            raise ValueError("tier must be an integer between 1 and 4")
        if classification not in {"public", "internal", "confidential", "restricted"}:
            raise ValueError(
                "data_classification must be public, internal, confidential, or restricted"
            )
        for field_name, item in (("cluster", cluster), ("namespace", namespace)):
            if not isinstance(item, str) or not TYPE_NAME.fullmatch(item):
                raise ValueError(f"{field_name} must be a lowercase platform identifier")
        repository = value.get("repository")
        if repository is not None and (
            not isinstance(repository, str) or not GITHUB_REPOSITORY.fullmatch(repository)
        ):
            raise ValueError("repository must be null or an HTTPS GitHub repository URL")
        runbook = value.get("runbook")
        if runbook is not None and (
            not isinstance(runbook, str) or not RUNBOOK_PATH.fullmatch(runbook)
        ):
            raise ValueError("runbook must be null or a docs/runbooks Markdown path")
        slo_target = value.get("slo_target")
        if slo_target is not None:
            if isinstance(slo_target, bool) or not isinstance(slo_target, (int, float)):
                raise ValueError("slo_target must be null or a number")
            slo_target = float(slo_target)
            if not 90 <= slo_target <= 100:
                raise ValueError("slo_target must be between 90 and 100 percent")
        return cls(
            service_id=service_id,
            name=name,
            owner=owner,
            lifecycle=lifecycle,
            tier=tier,
            data_classification=classification,
            cluster=cluster,
            namespace=namespace,
            repository=repository,
            runbook=runbook,
            slo_target=slo_target,
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class GoldenPathRequest:
    service_id: str
    owner: str
    description: str
    namespace: str
    tier: int
    data_classification: str
    slo_target: float

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "GoldenPathRequest":
        if not isinstance(value, dict):
            raise ValueError("golden-path request must be an object")
        required = {item.name for item in cls.__dataclass_fields__.values()}
        missing = required - set(value)
        if missing:
            raise ValueError(f"missing golden-path fields: {', '.join(sorted(missing))}")
        unknown = set(value) - required
        if unknown:
            raise ValueError(f"unknown golden-path fields: {', '.join(sorted(unknown))}")
        service_id = value["service_id"]
        owner = value["owner"]
        description = value["description"]
        namespace = value["namespace"]
        tier = value["tier"]
        classification = value["data_classification"]
        slo_target = value["slo_target"]
        if not isinstance(service_id, str) or not TYPE_NAME.fullmatch(service_id):
            raise ValueError("service_id must be a lowercase service identifier")
        if not isinstance(owner, str) or not OWNER_NAME.fullmatch(owner):
            raise ValueError("owner must contain between 2 and 100 safe characters")
        if not isinstance(description, str) or not SAFE_DESCRIPTION.fullmatch(description):
            raise ValueError("description must contain between 10 and 200 safe characters")
        if not isinstance(namespace, str) or not TYPE_NAME.fullmatch(namespace):
            raise ValueError("namespace must be a lowercase platform identifier")
        if isinstance(tier, bool) or not isinstance(tier, int) or not 1 <= tier <= 4:
            raise ValueError("tier must be an integer between 1 and 4")
        if classification not in {"public", "internal", "confidential", "restricted"}:
            raise ValueError(
                "data_classification must be public, internal, confidential, or restricted"
            )
        if isinstance(slo_target, bool) or not isinstance(slo_target, (int, float)):
            raise ValueError("slo_target must be a number")
        normalized_slo = float(slo_target)
        if not 90 <= normalized_slo <= 100:
            raise ValueError("slo_target must be between 90 and 100 percent")
        return cls(
            service_id=service_id,
            owner=owner,
            description=description,
            namespace=namespace,
            tier=tier,
            data_classification=classification,
            slo_target=normalized_slo,
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class PolicyDecision:
    verdict: str
    risk: str
    reasons: list[str]
    approval_required: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class TopologyNode:
    node_id: str
    kind: str
    name: str
    observed_at: str
    cluster: str | None = None
    namespace: str | None = None
    attributes: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "TopologyNode":
        if not isinstance(value, dict):
            raise ValueError("each topology node must be an object")
        required = ("node_id", "kind", "name", "observed_at")
        missing = [key for key in required if not value.get(key)]
        if missing:
            raise ValueError(f"missing topology node fields: {', '.join(missing)}")
        allowed = {item.name for item in cls.__dataclass_fields__.values()}
        unknown = set(value) - allowed
        if unknown:
            raise ValueError(f"unknown topology node fields: {', '.join(sorted(unknown))}")
        node_id = str(value["node_id"])
        kind = str(value["kind"])
        name = str(value["name"])
        if not RESOURCE_ID.fullmatch(node_id):
            raise ValueError("node_id must be a lowercase canonical resource identifier")
        if not TYPE_NAME.fullmatch(kind):
            raise ValueError("kind must be a lowercase type name")
        if not name or len(name) > 200:
            raise ValueError("name must contain between 1 and 200 characters")
        for optional in ("cluster", "namespace"):
            item = value.get(optional)
            if item is not None and (not isinstance(item, str) or not item or len(item) > 100):
                raise ValueError(f"{optional} must be null or a non-empty string up to 100 characters")
        return cls(
            node_id=node_id,
            kind=kind,
            name=name,
            observed_at=_validate_timestamp(value["observed_at"], "observed_at"),
            cluster=value.get("cluster"),
            namespace=value.get("namespace"),
            attributes=_validate_attributes(value.get("attributes")),
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class TopologyEdge:
    source: str
    target: str
    relationship: str
    impact_direction: str
    observed_at: str
    attributes: dict[str, Any] = field(default_factory=dict)
    edge_id: str = ""

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "TopologyEdge":
        if not isinstance(value, dict):
            raise ValueError("each topology edge must be an object")
        required = ("source", "target", "relationship", "impact_direction", "observed_at")
        missing = [key for key in required if not value.get(key)]
        if missing:
            raise ValueError(f"missing topology edge fields: {', '.join(missing)}")
        allowed = {item.name for item in cls.__dataclass_fields__.values()}
        unknown = set(value) - allowed
        if unknown:
            raise ValueError(f"unknown topology edge fields: {', '.join(sorted(unknown))}")
        source = str(value["source"])
        target = str(value["target"])
        relationship = str(value["relationship"])
        impact_direction = str(value["impact_direction"])
        for endpoint_name, endpoint in (("source", source), ("target", target)):
            if not RESOURCE_ID.fullmatch(endpoint):
                raise ValueError(f"{endpoint_name} must be a lowercase canonical resource identifier")
        if source == target:
            raise ValueError("topology edges cannot reference the same source and target")
        if not TYPE_NAME.fullmatch(relationship):
            raise ValueError("relationship must be a lowercase type name")
        if impact_direction not in {"none", "source_to_target", "target_to_source", "bidirectional"}:
            raise ValueError(
                "impact_direction must be none, source_to_target, target_to_source, or bidirectional"
            )
        identity = f"{source}\0{relationship}\0{target}".encode("utf-8")
        expected_edge_id = f"edge_{hashlib.sha256(identity).hexdigest()[:20]}"
        supplied_edge_id = value.get("edge_id")
        if supplied_edge_id is not None and supplied_edge_id != expected_edge_id:
            raise ValueError("edge_id does not match the canonical edge identity")
        return cls(
            source=source,
            target=target,
            relationship=relationship,
            impact_direction=impact_direction,
            observed_at=_validate_timestamp(value["observed_at"], "observed_at"),
            attributes=_validate_attributes(value.get("attributes")),
            edge_id=expected_edge_id,
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class BlastRadiusEvaluationRequest:
    scenario: str
    root_node_id: str
    max_depth: int
    observed_affected: list[str]
    observed_at: str

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "BlastRadiusEvaluationRequest":
        if not isinstance(value, dict):
            raise ValueError("blast-radius evaluation must be an object")
        required = ("scenario", "root_node_id", "max_depth", "observed_affected", "observed_at")
        missing = [key for key in required if key not in value]
        if missing:
            raise ValueError(f"missing evaluation fields: {', '.join(missing)}")
        unknown = set(value) - set(required)
        if unknown:
            raise ValueError(f"unknown evaluation fields: {', '.join(sorted(unknown))}")
        scenario = value["scenario"]
        root_node_id = value["root_node_id"]
        max_depth = value["max_depth"]
        observed = value["observed_affected"]
        if not isinstance(scenario, str) or not TYPE_NAME.fullmatch(scenario):
            raise ValueError("scenario must be a lowercase type name")
        if not isinstance(root_node_id, str) or not RESOURCE_ID.fullmatch(root_node_id):
            raise ValueError("root_node_id must be a lowercase canonical resource identifier")
        if isinstance(max_depth, bool) or not isinstance(max_depth, int) or not 1 <= max_depth <= 8:
            raise ValueError("max_depth must be an integer between 1 and 8")
        if not isinstance(observed, list) or len(observed) > 500:
            raise ValueError("observed_affected must be an array containing at most 500 node identifiers")
        if any(not isinstance(item, str) or not RESOURCE_ID.fullmatch(item) for item in observed):
            raise ValueError("observed_affected must contain lowercase canonical resource identifiers")
        if len(observed) != len(set(observed)):
            raise ValueError("observed_affected must not contain duplicates")
        if root_node_id in observed:
            raise ValueError("observed_affected must not contain the root node")
        return cls(
            scenario=scenario,
            root_node_id=root_node_id,
            max_depth=max_depth,
            observed_affected=sorted(observed),
            observed_at=_validate_timestamp(value["observed_at"], "observed_at"),
        )
