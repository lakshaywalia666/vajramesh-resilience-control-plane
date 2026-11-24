from __future__ import annotations

import hashlib
from collections import Counter
from datetime import UTC, datetime, timedelta
from typing import Any

from . import __version__
from .engine import IncidentEngine, RootCauseRanker
from .golden_path import generate_python_api
from .golden_path_policy import evaluate_golden_path
from .models import (
    ActionRequest,
    BlastRadiusEvaluationRequest,
    Event,
    GoldenPathRequest,
    OWNER_NAME,
    ServiceRegistration,
    TopologyEdge,
    TopologyNode,
)
from .policy import PolicyEvaluator, policy_from_environment
from .retrieval import RunbookIndex
from .store import Store


class VajraMeshService:
    def __init__(
        self,
        store: Store,
        policy: PolicyEvaluator | None = None,
        knowledge: RunbookIndex | None = None,
    ) -> None:
        self.store = store
        self.incidents = IncidentEngine()
        self.ranker = RootCauseRanker()
        self.policy = policy or policy_from_environment()
        self.knowledge = knowledge or RunbookIndex.empty()

    def system_summary(self) -> dict[str, Any]:
        incidents = self.store.list_incidents()
        statuses = Counter(incident["status"] for incident in incidents)
        topology = self.store.topology()
        evaluations = self.store.topology_evaluations()
        catalog = self.catalog_services()["items"]
        golden_path = self.golden_path_requests()["items"]
        golden_statuses = Counter(item["status"] for item in golden_path)
        latest = evaluations[-1] if evaluations else None
        return {
            "service": "vajramesh",
            "version": __version__,
            "mode": "local-first",
            "generated_at": datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
            "incidents": {
                "total": len(incidents),
                "open": sum(value for key, value in statuses.items() if key != "verified"),
                "verified": statuses["verified"],
            },
            "topology": {
                "nodes": len(topology["nodes"]),
                "edges": len(topology["edges"]),
                "evaluations": len(evaluations),
                "latest_exact_match": latest["exact_match"] if latest else None,
            },
            "knowledge": {
                "documents": self.knowledge.document_count,
                "sections": self.knowledge.section_count,
                "action_capability": False,
                "explanation_mode": "deterministic_extractive",
                "poisoned_document_defense": True,
            },
            "catalog": {
                "registered_services": len(catalog),
                "meeting_baseline": sum(
                    item["scorecard"]["status"] in {"gold", "silver"}
                    for item in catalog
                ),
                "action_capability": False,
            },
            "golden_path": {
                "requests": len(golden_path),
                "awaiting_approval": golden_statuses["awaiting_approval"],
                "approved": golden_statuses["approved"],
                "expired": golden_statuses["expired"],
                "external_creation_implemented": False,
                "action_capability": False,
            },
            "safety": {
                "direct_execution": False,
                "approval_required": True,
                "retrieval_trust": "untrusted_reference",
            },
        }

    def search_knowledge(self, query: str, limit: int = 3) -> dict[str, Any]:
        response = self.knowledge.search(query, limit)
        query_hash = hashlib.sha256(query.strip().encode("utf-8")).hexdigest()
        self.store.audit(
            "retrieval-baseline",
            "knowledge.searched",
            f"query:{query_hash[:16]}",
            {
                "query_sha256": query_hash,
                "result_count": response["result_count"],
                "citations": [item["citation"] for item in response["results"]],
                "action_capability": False,
            },
        )
        return response

    def preview_python_api(self, payload: dict[str, Any]) -> dict[str, Any]:
        request = GoldenPathRequest.from_dict(payload)
        preview = generate_python_api(request)
        self.store.audit(
            "developer-portal",
            "golden_path.previewed",
            request.service_id,
            {
                "template_id": preview["template_id"],
                "template_version": preview["template_version"],
                "manifest_sha256": preview["manifest_sha256"],
                "file_count": preview["file_count"],
                "namespace": request.namespace,
                "action_capability": False,
            },
        )
        return preview

    @staticmethod
    def _golden_path_summary(value: dict[str, Any]) -> dict[str, Any]:
        return {key: value[key] for key in (
            "request_id",
            "service_id",
            "manifest_sha256",
            "status",
            "policy_decision",
            "approved_by",
            "expires_at",
            "created_at",
            "updated_at",
            "approved_at",
            "export_count",
        )}

    def create_golden_path_request(self, payload: dict[str, Any]) -> dict[str, Any]:
        request = GoldenPathRequest.from_dict(payload)
        preview = generate_python_api(request)
        expires_at = (
            datetime.now(UTC) + timedelta(hours=24)
        ).isoformat().replace("+00:00", "Z")
        return self.store.create_golden_path_request(
            request.to_dict(), preview, expires_at
        )

    def _golden_path_request(self, request_id: str) -> dict[str, Any]:
        value = self.store.golden_path_request(request_id)
        if not value:
            raise LookupError("golden-path request not found")
        expires_at = datetime.fromisoformat(value["expires_at"].replace("Z", "+00:00"))
        if value["status"] not in {"denied", "expired"} and expires_at <= datetime.now(UTC):
            value = self.store.expire_golden_path_request(request_id)
        return value

    def golden_path_requests(self) -> dict[str, Any]:
        items = [self._golden_path_summary(self._golden_path_request(item["request_id"]))
                 for item in self.store.golden_path_requests()]
        return {"items": items, "count": len(items), "action_capability": False}

    def golden_path_request(self, request_id: str) -> dict[str, Any]:
        return self._golden_path_request(request_id)

    def evaluate_golden_path_request(self, request_id: str) -> dict[str, Any]:
        value = self._golden_path_request(request_id)
        if value["status"] == "expired":
            raise ValueError("golden-path request has expired")
        if value["status"] != "previewed":
            raise ValueError(f"cannot evaluate request in {value['status']} state")
        decision = evaluate_golden_path(value["preview"])
        return self.store.record_golden_path_policy(request_id, decision.to_dict())

    def approve_golden_path_request(
        self, request_id: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        allowed = {"reviewer", "manifest_sha256"}
        unknown = set(payload) - allowed
        if unknown:
            raise ValueError(f"unknown approval fields: {', '.join(sorted(unknown))}")
        reviewer = payload.get("reviewer")
        manifest_sha256 = payload.get("manifest_sha256")
        if not isinstance(reviewer, str) or not OWNER_NAME.fullmatch(reviewer):
            raise ValueError("reviewer must contain between 2 and 100 safe characters")
        if (
            not isinstance(manifest_sha256, str)
            or len(manifest_sha256) != 64
            or any(character not in "0123456789abcdef" for character in manifest_sha256)
        ):
            raise ValueError("manifest_sha256 must be a lowercase SHA-256 digest")
        value = self._golden_path_request(request_id)
        if value["status"] == "expired":
            raise ValueError("golden-path request has expired")
        if value["status"] != "awaiting_approval":
            raise ValueError(f"cannot approve request in {value['status']} state")
        if manifest_sha256 != value["manifest_sha256"]:
            raise ValueError("approval digest does not match the immutable preview")
        return self.store.approve_golden_path_request(
            request_id, reviewer, manifest_sha256
        )

    def export_golden_path_request(self, request_id: str) -> dict[str, Any]:
        value = self._golden_path_request(request_id)
        if value["status"] == "expired":
            raise ValueError("golden-path request has expired")
        if value["status"] != "approved":
            raise ValueError("only an approved request can be exported")
        value = self.store.record_golden_path_export(request_id)
        return {
            "request_id": request_id,
            "approved_by": value["approved_by"],
            "approved_at": value["approved_at"],
            "expires_at": value["expires_at"],
            "manifest_sha256": value["manifest_sha256"],
            "preview": value["preview"],
            "output_type": "approved_repository_export",
            "external_creation_implemented": False,
            "action_capability": False,
        }

    def register_catalog_service(self, payload: dict[str, Any]) -> dict[str, Any]:
        registration = ServiceRegistration.from_dict(payload)
        stored = self.store.register_catalog_service(registration.to_dict())
        return self._catalog_entry(stored)

    def catalog_services(self) -> dict[str, Any]:
        items = [self._catalog_entry(item) for item in self.store.catalog_services()]
        return {
            "items": items,
            "count": len(items),
            "registration_effect": "metadata_only",
            "action_capability": False,
        }

    def catalog_service(self, service_id: str) -> dict[str, Any]:
        item = self.store.catalog_service(service_id)
        if not item:
            raise LookupError("catalog service not found")
        return self._catalog_entry(item)

    def _catalog_entry(self, item: dict[str, Any]) -> dict[str, Any]:
        evidence = self.store.catalog_service_evidence(item["name"])
        checks = [
            {"id": "ownership", "label": "Owner assigned", "passed": bool(item["owner"])},
            {
                "id": "repository",
                "label": "Source repository linked",
                "passed": bool(item["repository"]),
            },
            {
                "id": "runbook",
                "label": "Reviewed runbook available",
                "passed": bool(item["runbook"] and item["runbook"] in self.knowledge.source_paths),
            },
            {
                "id": "slo",
                "label": "SLO target declared",
                "passed": item["slo_target"] is not None,
            },
            {
                "id": "topology",
                "label": "Observed in digital twin",
                "passed": evidence["topology_observed"],
            },
            {
                "id": "identity",
                "label": "Workload identity verified",
                "passed": evidence["workload_identity_verified"],
            },
            {
                "id": "supply_chain",
                "label": "Signed deployment attested",
                "passed": evidence["signed_supply_chain"],
            },
        ]
        passed = sum(check["passed"] for check in checks)
        score = round(passed / len(checks) * 100)
        status = (
            "gold"
            if score >= 85
            else "silver"
            if score >= 70
            else "bronze"
            if score >= 50
            else "needs_attention"
        )
        return {
            **item,
            "scorecard": {
                "score": score,
                "status": status,
                "passed": passed,
                "total": len(checks),
                "checks": checks,
            },
            "operational_evidence": evidence,
            "action_capability": False,
        }

    def explain_knowledge(self, query: str, limit: int = 3) -> dict[str, Any]:
        response = self.knowledge.explain(query, limit)
        query_hash = hashlib.sha256(query.strip().encode("utf-8")).hexdigest()
        self.store.audit(
            "explanation-baseline",
            "knowledge.explained",
            f"query:{query_hash[:16]}",
            {
                "query_sha256": query_hash,
                "claim_count": response["claim_count"],
                "citations": [claim["citation"] for claim in response["claims"]],
                "poisoned_sections_excluded": response["guardrails"][
                    "poisoned_sections_excluded"
                ],
                "action_capability": False,
            },
        )
        return response

    def ingest(self, payload: dict[str, Any]) -> dict[str, Any]:
        with self.store.serialized():
            event = Event.from_dict(payload)
            inserted = self.store.save_event(event)
            if not inserted:
                existing = self.store.incident_for_event(event.event_id)
                if existing:
                    return {
                        "event_id": event.event_id,
                        "incident_id": existing["incident_id"],
                        "incident_created": False,
                        "duplicate": True,
                    }
            key = self.incidents.correlation_key(event)
            incident = self.store.find_active_incident(key)
            created = incident is None
            if created:
                incident = self.store.create_incident(
                    key, self.incidents.title(event), self.incidents.severity(event)
                )
            assert incident is not None
            self.store.attach_event(incident["incident_id"], event.event_id)
            events = self.store.events_for_incident(incident["incident_id"])
            self.store.replace_hypotheses(incident["incident_id"], self.ranker.rank(events))
            return {
                "event_id": event.event_id,
                "incident_id": incident["incident_id"],
                "incident_created": created,
                "duplicate": False,
            }

    def request_remediation(self, incident_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        incident = self.store.get_incident(incident_id)
        if not incident:
            raise LookupError("incident not found")
        request = ActionRequest.from_dict(payload)
        known_evidence = {event["event_id"] for event in incident["events"]}
        unknown = set(request.evidence) - known_evidence
        if unknown:
            raise ValueError(f"evidence is not linked to incident: {', '.join(sorted(unknown))}")
        decision = self.policy.evaluate(request, incident["status"])
        status = "awaiting_approval" if decision.approval_required else "denied"
        request_value = {
            "agent": request.agent,
            "requested_action": request.requested_action,
            "target": request.target,
            "target_revision": request.target_revision,
            "evidence": request.evidence,
            "confidence": request.confidence,
        }
        return self.store.create_remediation(
            incident_id, request_value, decision.to_dict(), status
        )

    def ingest_topology(self, payload: dict[str, Any]) -> dict[str, Any]:
        allowed = {"nodes", "edges"}
        unknown = set(payload) - allowed
        if unknown:
            raise ValueError(f"unknown topology snapshot fields: {', '.join(sorted(unknown))}")
        node_values = payload.get("nodes", [])
        edge_values = payload.get("edges", [])
        if not isinstance(node_values, list) or not isinstance(edge_values, list):
            raise ValueError("nodes and edges must be arrays")
        if not node_values and not edge_values:
            raise ValueError("topology snapshot must contain at least one node or edge")
        if len(node_values) > 500 or len(edge_values) > 2_000:
            raise ValueError("topology snapshot exceeds the 500-node or 2000-edge limit")
        nodes = [TopologyNode.from_dict(value) for value in node_values]
        edges = [TopologyEdge.from_dict(value) for value in edge_values]
        node_ids = [node.node_id for node in nodes]
        edge_ids = [edge.edge_id for edge in edges]
        if len(node_ids) != len(set(node_ids)):
            raise ValueError("topology snapshot contains duplicate node_id values")
        if len(edge_ids) != len(set(edge_ids)):
            raise ValueError("topology snapshot contains duplicate canonical edges")
        return self.store.upsert_topology(nodes, edges)

    def blast_radius(self, node_id: str, max_depth: int = 4) -> dict[str, Any]:
        if not 1 <= max_depth <= 8:
            raise ValueError("max_depth must be between 1 and 8")
        return self.store.blast_radius(node_id, max_depth)

    def evaluate_blast_radius(self, payload: dict[str, Any]) -> dict[str, Any]:
        request = BlastRadiusEvaluationRequest.from_dict(payload)
        with self.store.serialized():
            prediction = self.blast_radius(request.root_node_id, request.max_depth)
            known_nodes = {node["node_id"] for node in self.store.topology()["nodes"]}
            unknown = set(request.observed_affected) - known_nodes
            if unknown:
                raise ValueError(
                    f"observed_affected references unknown nodes: {', '.join(sorted(unknown))}"
                )
            predicted = {
                item["node"]["node_id"] for item in prediction["affected"]
            }
            observed = set(request.observed_affected)
            true_positives = predicted & observed
            false_positives = predicted - observed
            false_negatives = observed - predicted
            union = predicted | observed
            accuracy = len(true_positives) / len(union) if union else 1.0
            precision = len(true_positives) / len(predicted) if predicted else float(not observed)
            recall = len(true_positives) / len(observed) if observed else float(not predicted)
            f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
            return self.store.save_topology_evaluation(
                {
                    "scenario": request.scenario,
                    "root_node_id": request.root_node_id,
                    "max_depth": request.max_depth,
                    "predicted_affected": sorted(predicted),
                    "observed_affected": sorted(observed),
                    "true_positives": sorted(true_positives),
                    "false_positives": sorted(false_positives),
                    "false_negatives": sorted(false_negatives),
                    "accuracy": accuracy,
                    "precision": precision,
                    "recall": recall,
                    "f1": f1,
                    "exact_match": predicted == observed,
                    "observed_at": request.observed_at,
                }
            )

    def run_demo(self) -> dict[str, Any]:
        key = f"demo-{len(self.store.list_incidents()) + 1}"
        events = demo_events(key)
        results = [self.ingest(event) for event in events]
        incident_id = results[0]["incident_id"]
        incident = self.store.get_incident(incident_id)
        assert incident is not None
        top = incident["hypotheses"][0]
        remediation = self.request_remediation(
            incident_id,
            {
                "agent": "remediation-agent",
                "requested_action": "gitops_rollback",
                "target": f"vajrarange/{top['candidate']}",
                "target_revision": "last-known-good",
                "evidence": top["evidence"],
                "confidence": top["score"],
            },
        )
        approved = self.store.approve_remediation(remediation["remediation_id"], "demo-human")
        verified = self.store.verify_remediation(approved["remediation_id"], "verification-agent", True)
        return {
            "incident": self.store.get_incident(incident_id),
            "remediation": verified,
            "message": "Demo completed through policy, approval, GitOps proposal, and verification.",
        }


def demo_events(correlation_key: str) -> list[dict[str, Any]]:
    common = {
        "cluster": "development-cluster",
        "namespace": "vajrarange",
        "attributes": {"correlation_key": correlation_key},
    }
    return [
        {
            **common,
            "timestamp": "2026-08-05T14:03:00Z",
            "service": "ai-recommendation-service",
            "event_type": "runtime.unexpected_process",
            "source": "ebpf-sensor",
            "workload_identity": "spiffe://vajramesh.local/ns/vajrarange/sa/ai-recommendation-service",
        },
        {
            **common,
            "timestamp": "2026-08-05T14:04:00Z",
            "service": "ai-recommendation-service",
            "event_type": "security.secret_access",
            "source": "falco",
        },
        {
            **common,
            "timestamp": "2026-08-05T14:05:00Z",
            "service": "ai-recommendation-service",
            "event_type": "network.suspicious_outbound",
            "source": "hubble",
        },
        {
            **common,
            "timestamp": "2026-08-05T14:07:00Z",
            "service": "postgresql",
            "event_type": "database.latency_high",
            "source": "opentelemetry",
        },
        {
            **common,
            "timestamp": "2026-08-05T14:09:00Z",
            "service": "payment-service",
            "event_type": "slo.breached",
            "source": "prometheus",
        },
    ]
