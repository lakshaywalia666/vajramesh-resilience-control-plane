from __future__ import annotations

import json
import sqlite3
from collections import deque
from functools import wraps
from pathlib import Path
from threading import RLock
from typing import Any

from .models import Event, TopologyEdge, TopologyNode, new_id, utc_now


SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS events (
    event_id TEXT PRIMARY KEY,
    timestamp TEXT NOT NULL,
    cluster TEXT NOT NULL,
    namespace TEXT NOT NULL,
    service TEXT NOT NULL,
    event_type TEXT NOT NULL,
    source TEXT NOT NULL,
    payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS incidents (
    incident_id TEXT PRIMARY KEY,
    correlation_key TEXT NOT NULL,
    title TEXT NOT NULL,
    severity TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS active_incident_key
ON incidents(correlation_key) WHERE status NOT IN ('verified', 'closed');
CREATE TABLE IF NOT EXISTS incident_events (
    incident_id TEXT NOT NULL REFERENCES incidents(incident_id),
    event_id TEXT NOT NULL REFERENCES events(event_id),
    PRIMARY KEY (incident_id, event_id)
);
CREATE TABLE IF NOT EXISTS hypotheses (
    incident_id TEXT NOT NULL REFERENCES incidents(incident_id),
    rank INTEGER NOT NULL,
    candidate TEXT NOT NULL,
    score REAL NOT NULL,
    evidence TEXT NOT NULL,
    PRIMARY KEY (incident_id, rank)
);
CREATE TABLE IF NOT EXISTS remediations (
    remediation_id TEXT PRIMARY KEY,
    incident_id TEXT NOT NULL REFERENCES incidents(incident_id),
    status TEXT NOT NULL,
    request TEXT NOT NULL,
    decision TEXT NOT NULL,
    gitops_branch TEXT,
    created_at TEXT NOT NULL,
    approved_at TEXT,
    verified_at TEXT
);
CREATE TABLE IF NOT EXISTS audit_records (
    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    subject TEXT NOT NULL,
    detail TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS topology_nodes (
    node_id TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    name TEXT NOT NULL,
    cluster TEXT,
    namespace TEXT,
    observed_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    attributes TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS topology_nodes_kind ON topology_nodes(kind);
CREATE TABLE IF NOT EXISTS topology_edges (
    edge_id TEXT PRIMARY KEY,
    source_node_id TEXT NOT NULL REFERENCES topology_nodes(node_id) ON DELETE CASCADE,
    target_node_id TEXT NOT NULL REFERENCES topology_nodes(node_id) ON DELETE CASCADE,
    relationship TEXT NOT NULL,
    impact_direction TEXT NOT NULL,
    observed_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    attributes TEXT NOT NULL,
    UNIQUE (source_node_id, relationship, target_node_id)
);
CREATE INDEX IF NOT EXISTS topology_edges_source ON topology_edges(source_node_id);
CREATE INDEX IF NOT EXISTS topology_edges_target ON topology_edges(target_node_id);
CREATE TABLE IF NOT EXISTS topology_evaluations (
    evaluation_id TEXT PRIMARY KEY,
    scenario TEXT NOT NULL,
    root_node_id TEXT NOT NULL REFERENCES topology_nodes(node_id),
    max_depth INTEGER NOT NULL,
    predicted_affected TEXT NOT NULL,
    observed_affected TEXT NOT NULL,
    true_positives TEXT NOT NULL,
    false_positives TEXT NOT NULL,
    false_negatives TEXT NOT NULL,
    accuracy REAL NOT NULL,
    precision REAL NOT NULL,
    recall REAL NOT NULL,
    f1 REAL NOT NULL,
    exact_match INTEGER NOT NULL,
    observed_at TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS topology_evaluations_root ON topology_evaluations(root_node_id);
CREATE TABLE IF NOT EXISTS service_catalog (
    service_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    owner TEXT NOT NULL,
    lifecycle TEXT NOT NULL,
    tier INTEGER NOT NULL,
    data_classification TEXT NOT NULL,
    cluster TEXT NOT NULL,
    namespace TEXT NOT NULL,
    repository TEXT,
    runbook TEXT,
    slo_target REAL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS service_catalog_owner ON service_catalog(owner);
CREATE TABLE IF NOT EXISTS golden_path_requests (
    request_id TEXT PRIMARY KEY,
    service_id TEXT NOT NULL,
    manifest_sha256 TEXT NOT NULL,
    request TEXT NOT NULL,
    preview TEXT NOT NULL,
    status TEXT NOT NULL,
    policy_decision TEXT,
    approved_by TEXT,
    expires_at TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    approved_at TEXT,
    export_count INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS golden_path_requests_service
ON golden_path_requests(service_id, created_at);
CREATE INDEX IF NOT EXISTS golden_path_requests_status
ON golden_path_requests(status, expires_at);
"""


def synchronized(method: Any) -> Any:
    @wraps(method)
    def wrapper(self: "Store", *args: Any, **kwargs: Any) -> Any:
        with self._lock:
            return method(self, *args, **kwargs)

    return wrapper


class Store:
    def __init__(self, database: str | Path = "data/vajramesh.db") -> None:
        self.database = str(database)
        self._lock = RLock()
        if self.database != ":memory:":
            Path(self.database).parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(self.database, check_same_thread=False)
        self.connection.row_factory = sqlite3.Row
        self.connection.executescript(SCHEMA)

    def serialized(self) -> RLock:
        return self._lock

    @synchronized
    def close(self) -> None:
        self.connection.close()

    @synchronized
    def backup_to(self, destination: str | Path) -> dict[str, Any]:
        destination_path = Path(destination)
        if destination_path.exists():
            raise FileExistsError(f"backup destination already exists: {destination_path}")
        if self.database != ":memory:" and destination_path.resolve() == Path(self.database).resolve():
            raise ValueError("backup destination must differ from the live database")
        destination_path.parent.mkdir(parents=True, exist_ok=True)
        target = sqlite3.connect(destination_path)
        try:
            self.connection.backup(target)
        finally:
            target.close()
        return self.database_summary(destination_path)

    @staticmethod
    def database_summary(database: str | Path) -> dict[str, Any]:
        path = Path(database)
        if not path.is_file():
            raise FileNotFoundError(f"SQLite database not found: {path}")
        connection = sqlite3.connect(path)
        connection.row_factory = sqlite3.Row
        try:
            integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
            tables = [
                row["name"]
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
                ).fetchall()
            ]
            counts = {
                table: connection.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
                for table in tables
            }
            return {"integrity": integrity, "tables": counts}
        finally:
            connection.close()

    @staticmethod
    def verify_restore(backup: str | Path, restore_target: str | Path) -> dict[str, Any]:
        backup_path = Path(backup)
        restore_path = Path(restore_target)
        if not backup_path.is_file():
            raise FileNotFoundError(f"backup not found: {backup_path}")
        if restore_path.exists():
            raise FileExistsError(f"restore target already exists: {restore_path}")
        restore_path.parent.mkdir(parents=True, exist_ok=True)
        source = sqlite3.connect(backup_path)
        target = sqlite3.connect(restore_path)
        try:
            source.backup(target)
        finally:
            target.close()
            source.close()
        backup_summary = Store.database_summary(backup_path)
        restored_summary = Store.database_summary(restore_path)
        if backup_summary["integrity"] != "ok" or restored_summary["integrity"] != "ok":
            raise sqlite3.DatabaseError("SQLite integrity check failed")
        if backup_summary["tables"] != restored_summary["tables"]:
            raise sqlite3.DatabaseError("restored table counts differ from the backup")
        return {"backup": backup_summary, "restored": restored_summary, "equivalent": True}

    @synchronized
    def save_event(self, event: Event) -> bool:
        cursor = self.connection.execute(
            "INSERT OR IGNORE INTO events VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                event.event_id,
                event.timestamp,
                event.cluster,
                event.namespace,
                event.service,
                event.event_type,
                event.source,
                json.dumps(event.to_dict(), sort_keys=True),
            ),
        )
        self.connection.commit()
        return cursor.rowcount == 1

    @synchronized
    def upsert_topology(
        self, nodes: list[TopologyNode], edges: list[TopologyEdge]
    ) -> dict[str, Any]:
        node_ids = [node.node_id for node in nodes]
        edge_ids = [edge.edge_id for edge in edges]
        existing_nodes = {
            row["node_id"]: row["observed_at"]
            for row in self.connection.execute("SELECT node_id, observed_at FROM topology_nodes").fetchall()
            if row["node_id"] in node_ids
        }
        existing_edges = {
            row["edge_id"]: row["observed_at"]
            for row in self.connection.execute("SELECT edge_id, observed_at FROM topology_edges").fetchall()
            if row["edge_id"] in edge_ids
        }
        now = utc_now()
        with self.connection:
            for node in nodes:
                self.connection.execute(
                    """INSERT INTO topology_nodes
                       (node_id, kind, name, cluster, namespace, observed_at, updated_at, attributes)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                       ON CONFLICT(node_id) DO UPDATE SET
                         kind = excluded.kind,
                         name = excluded.name,
                         cluster = excluded.cluster,
                         namespace = excluded.namespace,
                         observed_at = excluded.observed_at,
                         updated_at = excluded.updated_at,
                         attributes = excluded.attributes
                       WHERE excluded.observed_at > topology_nodes.observed_at""",
                    (
                        node.node_id,
                        node.kind,
                        node.name,
                        node.cluster,
                        node.namespace,
                        node.observed_at,
                        now,
                        json.dumps(node.attributes, sort_keys=True),
                    ),
                )
            for edge in edges:
                endpoint_count = self.connection.execute(
                    "SELECT COUNT(*) FROM topology_nodes WHERE node_id IN (?, ?)",
                    (edge.source, edge.target),
                ).fetchone()[0]
                if endpoint_count != 2:
                    missing = [
                        endpoint
                        for endpoint in (edge.source, edge.target)
                        if not self.connection.execute(
                            "SELECT 1 FROM topology_nodes WHERE node_id = ?", (endpoint,)
                        ).fetchone()
                    ]
                    raise ValueError(f"topology edge references unknown nodes: {', '.join(missing)}")
                self.connection.execute(
                    """INSERT INTO topology_edges
                       (edge_id, source_node_id, target_node_id, relationship, impact_direction,
                        observed_at, updated_at, attributes)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                       ON CONFLICT(edge_id) DO UPDATE SET
                         impact_direction = excluded.impact_direction,
                         observed_at = excluded.observed_at,
                         updated_at = excluded.updated_at,
                         attributes = excluded.attributes
                       WHERE excluded.observed_at > topology_edges.observed_at""",
                    (
                        edge.edge_id,
                        edge.source,
                        edge.target,
                        edge.relationship,
                        edge.impact_direction,
                        edge.observed_at,
                        now,
                        json.dumps(edge.attributes, sort_keys=True),
                    ),
                )
            def observation_counts(
                identifiers: list[str], observations: dict[str, str], timestamps: dict[str, str]
            ) -> dict[str, int]:
                return {
                    "received": len(identifiers),
                    "created": sum(identifier not in observations for identifier in identifiers),
                    "updated": sum(
                        identifier in observations and timestamps[identifier] > observations[identifier]
                        for identifier in identifiers
                    ),
                    "unchanged": sum(
                        identifier in observations and timestamps[identifier] == observations[identifier]
                        for identifier in identifiers
                    ),
                    "stale": sum(
                        identifier in observations and timestamps[identifier] < observations[identifier]
                        for identifier in identifiers
                    ),
                }

            result = {
                "nodes": observation_counts(
                    node_ids, existing_nodes, {node.node_id: node.observed_at for node in nodes}
                ),
                "edges": observation_counts(
                    edge_ids, existing_edges, {edge.edge_id: edge.observed_at for edge in edges}
                ),
            }
            self.connection.execute(
                "INSERT INTO audit_records (timestamp, actor, action, subject, detail) VALUES (?, ?, ?, ?, ?)",
                (now, "topology-ingestor", "topology.observed", "digital-twin", json.dumps(result, sort_keys=True)),
            )
        return result

    @staticmethod
    def _decode_topology_node(row: sqlite3.Row) -> dict[str, Any]:
        value = dict(row)
        value["attributes"] = json.loads(value["attributes"])
        return value

    @staticmethod
    def _decode_topology_edge(row: sqlite3.Row) -> dict[str, Any]:
        value = dict(row)
        value["source"] = value.pop("source_node_id")
        value["target"] = value.pop("target_node_id")
        value["attributes"] = json.loads(value["attributes"])
        return value

    @synchronized
    def topology(self) -> dict[str, Any]:
        nodes = self.connection.execute(
            "SELECT * FROM topology_nodes ORDER BY kind, node_id"
        ).fetchall()
        edges = self.connection.execute(
            "SELECT * FROM topology_edges ORDER BY source_node_id, relationship, target_node_id"
        ).fetchall()
        return {
            "nodes": [self._decode_topology_node(row) for row in nodes],
            "edges": [self._decode_topology_edge(row) for row in edges],
        }

    @synchronized
    def blast_radius(self, node_id: str, max_depth: int) -> dict[str, Any]:
        nodes = {
            row["node_id"]: self._decode_topology_node(row)
            for row in self.connection.execute("SELECT * FROM topology_nodes").fetchall()
        }
        if node_id not in nodes:
            raise LookupError("topology node not found")
        edge_rows = self.connection.execute("SELECT * FROM topology_edges").fetchall()
        adjacency: dict[str, list[tuple[str, dict[str, Any]]]] = {}
        for row in edge_rows:
            edge = self._decode_topology_edge(row)
            directions: list[tuple[str, str]] = []
            if edge["impact_direction"] in {"source_to_target", "bidirectional"}:
                directions.append((edge["source"], edge["target"]))
            if edge["impact_direction"] in {"target_to_source", "bidirectional"}:
                directions.append((edge["target"], edge["source"]))
            for origin, affected in directions:
                adjacency.setdefault(origin, []).append((affected, edge))
        for origin in adjacency:
            adjacency[origin].sort(key=lambda item: (item[0], item[1]["relationship"], item[1]["edge_id"]))

        visited = {node_id}
        queue: deque[tuple[str, int, list[str], list[str]]] = deque(
            [(node_id, 0, [node_id], [])]
        )
        affected_nodes: list[dict[str, Any]] = []
        while queue:
            current, depth, path, relationships = queue.popleft()
            if depth >= max_depth:
                continue
            for affected, edge in adjacency.get(current, []):
                if affected in visited:
                    continue
                visited.add(affected)
                next_path = [*path, affected]
                next_relationships = [*relationships, edge["relationship"]]
                next_depth = depth + 1
                affected_nodes.append(
                    {
                        "node": nodes[affected],
                        "depth": next_depth,
                        "path": next_path,
                        "relationships": next_relationships,
                    }
                )
                queue.append((affected, next_depth, next_path, next_relationships))
        affected_nodes.sort(key=lambda item: (item["depth"], item["node"]["kind"], item["node"]["node_id"]))
        by_kind: dict[str, int] = {}
        for item in affected_nodes:
            kind = item["node"]["kind"]
            by_kind[kind] = by_kind.get(kind, 0) + 1
        return {
            "root": nodes[node_id],
            "max_depth": max_depth,
            "affected_count": len(affected_nodes),
            "affected_by_kind": dict(sorted(by_kind.items())),
            "affected": affected_nodes,
        }

    @staticmethod
    def _decode_topology_evaluation(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
        value = dict(row)
        for key in (
            "predicted_affected",
            "observed_affected",
            "true_positives",
            "false_positives",
            "false_negatives",
        ):
            value[key] = json.loads(value[key])
        value["exact_match"] = bool(value["exact_match"])
        return value

    @synchronized
    def save_topology_evaluation(self, value: dict[str, Any]) -> dict[str, Any]:
        evaluation = {
            **value,
            "evaluation_id": new_id("eval"),
            "created_at": utc_now(),
        }
        encoded = dict(evaluation)
        for key in (
            "predicted_affected",
            "observed_affected",
            "true_positives",
            "false_positives",
            "false_negatives",
        ):
            encoded[key] = json.dumps(encoded[key], sort_keys=True)
        encoded["exact_match"] = int(encoded["exact_match"])
        with self.connection:
            self.connection.execute(
                """INSERT INTO topology_evaluations
                   (evaluation_id, scenario, root_node_id, max_depth, predicted_affected,
                    observed_affected, true_positives, false_positives, false_negatives,
                    accuracy, precision, recall, f1, exact_match, observed_at, created_at)
                   VALUES (:evaluation_id, :scenario, :root_node_id, :max_depth,
                           :predicted_affected, :observed_affected, :true_positives,
                           :false_positives, :false_negatives, :accuracy, :precision,
                           :recall, :f1, :exact_match, :observed_at, :created_at)""",
                encoded,
            )
            self.connection.execute(
                "INSERT INTO audit_records (timestamp, actor, action, subject, detail) VALUES (?, ?, ?, ?, ?)",
                (
                    evaluation["created_at"],
                    "blast-radius-evaluator",
                    "topology.blast_radius_evaluated",
                    evaluation["evaluation_id"],
                    json.dumps(
                        {
                            "scenario": evaluation["scenario"],
                            "root_node_id": evaluation["root_node_id"],
                            "accuracy": evaluation["accuracy"],
                            "f1": evaluation["f1"],
                            "exact_match": evaluation["exact_match"],
                        },
                        sort_keys=True,
                    ),
                ),
            )
        return evaluation

    @synchronized
    def topology_evaluations(self) -> list[dict[str, Any]]:
        rows = self.connection.execute(
            "SELECT * FROM topology_evaluations ORDER BY created_at, evaluation_id"
        ).fetchall()
        return [self._decode_topology_evaluation(row) for row in rows]

    @synchronized
    def register_catalog_service(self, value: dict[str, Any]) -> dict[str, Any]:
        count = self.connection.execute("SELECT COUNT(*) FROM service_catalog").fetchone()[0]
        if count >= 500:
            raise ValueError("service catalog has reached the 500-service limit")
        now = utc_now()
        record = {**value, "created_at": now, "updated_at": now}
        try:
            with self.connection:
                self.connection.execute(
                    """INSERT INTO service_catalog
                       (service_id, name, owner, lifecycle, tier, data_classification,
                        cluster, namespace, repository, runbook, slo_target, created_at, updated_at)
                       VALUES (:service_id, :name, :owner, :lifecycle, :tier,
                               :data_classification, :cluster, :namespace, :repository,
                               :runbook, :slo_target, :created_at, :updated_at)""",
                    record,
                )
        except sqlite3.IntegrityError as exc:
            raise ValueError("service_id is already registered") from exc
        self.audit(
            "developer-portal",
            "catalog.service_registered",
            record["service_id"],
            {
                "owner": record["owner"],
                "lifecycle": record["lifecycle"],
                "tier": record["tier"],
                "cluster": record["cluster"],
                "namespace": record["namespace"],
            },
        )
        return record

    @synchronized
    def catalog_services(self) -> list[dict[str, Any]]:
        rows = self.connection.execute(
            "SELECT * FROM service_catalog ORDER BY tier, name, service_id"
        ).fetchall()
        return [dict(row) for row in rows]

    @synchronized
    def catalog_service(self, service_id: str) -> dict[str, Any] | None:
        row = self.connection.execute(
            "SELECT * FROM service_catalog WHERE service_id = ?", (service_id,)
        ).fetchone()
        return dict(row) if row else None

    @synchronized
    def catalog_service_evidence(self, service_name: str) -> dict[str, Any]:
        event_rows = self.connection.execute(
            "SELECT event_type, payload FROM events WHERE service = ? ORDER BY timestamp, event_id",
            (service_name,),
        ).fetchall()
        payloads = [json.loads(row["payload"]) for row in event_rows]
        topology_count = self.connection.execute(
            """SELECT COUNT(*) FROM topology_nodes
               WHERE kind = 'service' AND (name = ? OR node_id = ?)""",
            (service_name, f"service:{service_name}"),
        ).fetchone()[0]
        open_incidents = self.connection.execute(
            """SELECT COUNT(DISTINCT i.incident_id)
               FROM incidents i
               JOIN incident_events ie ON ie.incident_id = i.incident_id
               JOIN events e ON e.event_id = ie.event_id
               WHERE e.service = ? AND i.status NOT IN ('verified', 'closed')""",
            (service_name,),
        ).fetchone()[0]
        return {
            "event_count": len(event_rows),
            "topology_observed": topology_count > 0,
            "workload_identity_verified": any(
                payload.get("workload_identity")
                and payload.get("attributes", {}).get("identity_verified") is True
                for payload in payloads
            ),
            "signed_supply_chain": any(
                row["event_type"] == "deployment.attested" for row in event_rows
            ),
            "open_incidents": open_incidents,
        }

    @staticmethod
    def _decode_golden_path_request(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
        value = dict(row)
        for key in ("request", "preview", "policy_decision"):
            if isinstance(value.get(key), str):
                value[key] = json.loads(value[key])
        return value

    @synchronized
    def create_golden_path_request(
        self, request: dict[str, Any], preview: dict[str, Any], expires_at: str
    ) -> dict[str, Any]:
        now = utc_now()
        record = {
            "request_id": new_id("gpr"),
            "service_id": request["service_id"],
            "manifest_sha256": preview["manifest_sha256"],
            "request": json.dumps(request, sort_keys=True),
            "preview": json.dumps(preview, sort_keys=True),
            "status": "previewed",
            "policy_decision": None,
            "approved_by": None,
            "expires_at": expires_at,
            "created_at": now,
            "updated_at": now,
            "approved_at": None,
            "export_count": 0,
        }
        with self.connection:
            self.connection.execute(
                """INSERT INTO golden_path_requests
                   (request_id, service_id, manifest_sha256, request, preview, status,
                    policy_decision, approved_by, expires_at, created_at, updated_at,
                    approved_at, export_count)
                   VALUES (:request_id, :service_id, :manifest_sha256, :request, :preview,
                           :status, :policy_decision, :approved_by, :expires_at, :created_at,
                           :updated_at, :approved_at, :export_count)""",
                record,
            )
        self.audit(
            "developer-portal",
            "golden_path.requested",
            record["request_id"],
            {
                "service_id": record["service_id"],
                "manifest_sha256": record["manifest_sha256"],
                "expires_at": expires_at,
                "action_capability": False,
            },
        )
        return self._decode_golden_path_request(record)

    @synchronized
    def golden_path_requests(self) -> list[dict[str, Any]]:
        rows = self.connection.execute(
            "SELECT * FROM golden_path_requests ORDER BY created_at DESC, request_id DESC"
        ).fetchall()
        return [self._decode_golden_path_request(row) for row in rows]

    @synchronized
    def golden_path_request(self, request_id: str) -> dict[str, Any] | None:
        row = self.connection.execute(
            "SELECT * FROM golden_path_requests WHERE request_id = ?", (request_id,)
        ).fetchone()
        return self._decode_golden_path_request(row) if row else None

    @synchronized
    def record_golden_path_policy(
        self, request_id: str, decision: dict[str, Any]
    ) -> dict[str, Any]:
        status = "awaiting_approval" if decision["approval_required"] else "denied"
        now = utc_now()
        with self.connection:
            cursor = self.connection.execute(
                """UPDATE golden_path_requests
                   SET status = ?, policy_decision = ?, updated_at = ?
                   WHERE request_id = ? AND status = 'previewed' AND expires_at > ?""",
                (status, json.dumps(decision, sort_keys=True), now, request_id, now),
            )
        if cursor.rowcount != 1:
            raise ValueError("golden-path request is not in previewed state")
        self.audit(
            "platform-policy",
            "golden_path.policy_evaluated",
            request_id,
            {"verdict": decision["verdict"], "risk": decision["risk"]},
        )
        return self.golden_path_request(request_id)  # type: ignore[return-value]

    @synchronized
    def approve_golden_path_request(
        self, request_id: str, reviewer: str, manifest_sha256: str
    ) -> dict[str, Any]:
        now = utc_now()
        with self.connection:
            cursor = self.connection.execute(
                """UPDATE golden_path_requests
                   SET status = 'approved', approved_by = ?, approved_at = ?, updated_at = ?
                   WHERE request_id = ? AND status = 'awaiting_approval'
                         AND manifest_sha256 = ? AND expires_at > ?""",
                (reviewer, now, now, request_id, manifest_sha256, now),
            )
        if cursor.rowcount != 1:
            raise ValueError("request state or manifest digest does not permit approval")
        self.audit(
            reviewer,
            "golden_path.approved",
            request_id,
            {"manifest_sha256": manifest_sha256},
        )
        return self.golden_path_request(request_id)  # type: ignore[return-value]

    @synchronized
    def expire_golden_path_request(self, request_id: str) -> dict[str, Any]:
        now = utc_now()
        with self.connection:
            cursor = self.connection.execute(
                """UPDATE golden_path_requests SET status = 'expired', updated_at = ?
                   WHERE request_id = ? AND status IN ('previewed', 'awaiting_approval', 'approved')""",
                (now, request_id),
            )
        if cursor.rowcount:
            self.audit("system", "golden_path.expired", request_id, {})
        value = self.golden_path_request(request_id)
        if not value:
            raise LookupError("golden-path request not found")
        return value

    @synchronized
    def record_golden_path_export(self, request_id: str) -> dict[str, Any]:
        now = utc_now()
        with self.connection:
            cursor = self.connection.execute(
                """UPDATE golden_path_requests
                   SET export_count = export_count + 1, updated_at = ?
                   WHERE request_id = ? AND status = 'approved' AND expires_at > ?""",
                (now, request_id, now),
            )
        if cursor.rowcount != 1:
            raise ValueError("only an approved request can be exported")
        self.audit(
            "developer-portal",
            "golden_path.exported",
            request_id,
            {"action_capability": False},
        )
        return self.golden_path_request(request_id)  # type: ignore[return-value]

    @synchronized
    def incident_for_event(self, event_id: str) -> dict[str, Any] | None:
        row = self.connection.execute(
            """SELECT i.* FROM incidents i
               JOIN incident_events ie ON ie.incident_id = i.incident_id
               WHERE ie.event_id = ? ORDER BY i.created_at LIMIT 1""",
            (event_id,),
        ).fetchone()
        return dict(row) if row else None

    @synchronized
    def find_active_incident(self, correlation_key: str) -> dict[str, Any] | None:
        row = self.connection.execute(
            "SELECT * FROM incidents WHERE correlation_key = ? AND status NOT IN ('verified', 'closed')",
            (correlation_key,),
        ).fetchone()
        return dict(row) if row else None

    @synchronized
    def create_incident(self, correlation_key: str, title: str, severity: str) -> dict[str, Any]:
        now = utc_now()
        incident = {
            "incident_id": new_id("inc"),
            "correlation_key": correlation_key,
            "title": title,
            "severity": severity,
            "status": "investigating",
            "created_at": now,
            "updated_at": now,
        }
        self.connection.execute(
            "INSERT INTO incidents VALUES (:incident_id, :correlation_key, :title, :severity, :status, :created_at, :updated_at)",
            incident,
        )
        self.connection.commit()
        self.audit("system", "incident.created", incident["incident_id"], {"correlation_key": correlation_key})
        return incident

    @synchronized
    def attach_event(self, incident_id: str, event_id: str) -> None:
        self.connection.execute(
            "INSERT OR IGNORE INTO incident_events (incident_id, event_id) VALUES (?, ?)",
            (incident_id, event_id),
        )
        self.connection.execute(
            "UPDATE incidents SET updated_at = ? WHERE incident_id = ?", (utc_now(), incident_id)
        )
        self.connection.commit()

    @synchronized
    def events_for_incident(self, incident_id: str) -> list[dict[str, Any]]:
        rows = self.connection.execute(
            """SELECT e.payload FROM events e JOIN incident_events ie ON e.event_id = ie.event_id
               WHERE ie.incident_id = ? ORDER BY e.timestamp, e.event_id""",
            (incident_id,),
        ).fetchall()
        return [json.loads(row["payload"]) for row in rows]

    @synchronized
    def replace_hypotheses(self, incident_id: str, hypotheses: list[dict[str, Any]]) -> None:
        with self.connection:
            self.connection.execute("DELETE FROM hypotheses WHERE incident_id = ?", (incident_id,))
            for rank, hypothesis in enumerate(hypotheses, start=1):
                self.connection.execute(
                    "INSERT INTO hypotheses VALUES (?, ?, ?, ?, ?)",
                    (
                        incident_id,
                        rank,
                        hypothesis["candidate"],
                        hypothesis["score"],
                        json.dumps(hypothesis["evidence"]),
                    ),
                )

    @synchronized
    def list_incidents(self) -> list[dict[str, Any]]:
        rows = self.connection.execute("SELECT * FROM incidents ORDER BY created_at DESC").fetchall()
        return [dict(row) for row in rows]

    @synchronized
    def get_incident(self, incident_id: str) -> dict[str, Any] | None:
        row = self.connection.execute("SELECT * FROM incidents WHERE incident_id = ?", (incident_id,)).fetchone()
        if not row:
            return None
        result = dict(row)
        result["events"] = self.events_for_incident(incident_id)
        hypotheses = self.connection.execute(
            "SELECT rank, candidate, score, evidence FROM hypotheses WHERE incident_id = ? ORDER BY rank",
            (incident_id,),
        ).fetchall()
        result["hypotheses"] = [
            {**dict(item), "evidence": json.loads(item["evidence"])} for item in hypotheses
        ]
        remediations = self.connection.execute(
            "SELECT * FROM remediations WHERE incident_id = ? ORDER BY created_at", (incident_id,)
        ).fetchall()
        result["remediations"] = [self._decode_remediation(dict(item)) for item in remediations]
        return result

    @synchronized
    def create_remediation(
        self, incident_id: str, request: dict[str, Any], decision: dict[str, Any], status: str
    ) -> dict[str, Any]:
        remediation = {
            "remediation_id": new_id("rem"),
            "incident_id": incident_id,
            "status": status,
            "request": json.dumps(request, sort_keys=True),
            "decision": json.dumps(decision, sort_keys=True),
            "gitops_branch": None,
            "created_at": utc_now(),
            "approved_at": None,
            "verified_at": None,
        }
        self.connection.execute(
            """INSERT INTO remediations
               (remediation_id, incident_id, status, request, decision, gitops_branch, created_at, approved_at, verified_at)
               VALUES (:remediation_id, :incident_id, :status, :request, :decision, :gitops_branch, :created_at, :approved_at, :verified_at)""",
            remediation,
        )
        self.connection.commit()
        self.audit(request["agent"], "remediation.requested", remediation["remediation_id"], decision)
        return self._decode_remediation(remediation)

    @synchronized
    def get_remediation(self, remediation_id: str) -> dict[str, Any] | None:
        row = self.connection.execute(
            "SELECT * FROM remediations WHERE remediation_id = ?", (remediation_id,)
        ).fetchone()
        return self._decode_remediation(dict(row)) if row else None

    @synchronized
    def approve_remediation(self, remediation_id: str, actor: str) -> dict[str, Any]:
        remediation = self.get_remediation(remediation_id)
        if not remediation:
            raise LookupError("remediation not found")
        if remediation["status"] != "awaiting_approval":
            raise ValueError(f"cannot approve remediation in {remediation['status']} state")
        branch = f"remediation/{remediation['incident_id']}/{remediation_id}"
        now = utc_now()
        self.connection.execute(
            "UPDATE remediations SET status = 'gitops_proposed', gitops_branch = ?, approved_at = ? WHERE remediation_id = ?",
            (branch, now, remediation_id),
        )
        self.connection.execute(
            "UPDATE incidents SET status = 'remediating', updated_at = ? WHERE incident_id = ?",
            (now, remediation["incident_id"]),
        )
        self.connection.commit()
        self.audit(actor, "remediation.approved", remediation_id, {"gitops_branch": branch})
        return self.get_remediation(remediation_id)  # type: ignore[return-value]

    @synchronized
    def verify_remediation(self, remediation_id: str, actor: str, recovered: bool) -> dict[str, Any]:
        remediation = self.get_remediation(remediation_id)
        if not remediation:
            raise LookupError("remediation not found")
        if remediation["status"] != "gitops_proposed":
            raise ValueError(f"cannot verify remediation in {remediation['status']} state")
        remediation_status = "verified" if recovered else "verification_failed"
        incident_status = "verified" if recovered else "investigating"
        now = utc_now()
        with self.connection:
            self.connection.execute(
                "UPDATE remediations SET status = ?, verified_at = ? WHERE remediation_id = ?",
                (remediation_status, now, remediation_id),
            )
            self.connection.execute(
                "UPDATE incidents SET status = ?, updated_at = ? WHERE incident_id = ?",
                (incident_status, now, remediation["incident_id"]),
            )
        self.audit(actor, "remediation.verified", remediation_id, {"recovered": recovered})
        return self.get_remediation(remediation_id)  # type: ignore[return-value]

    @synchronized
    def audit(self, actor: str, action: str, subject: str, detail: dict[str, Any]) -> None:
        self.connection.execute(
            "INSERT INTO audit_records (timestamp, actor, action, subject, detail) VALUES (?, ?, ?, ?, ?)",
            (utc_now(), actor, action, subject, json.dumps(detail, sort_keys=True)),
        )
        self.connection.commit()

    @synchronized
    def audit_records(self) -> list[dict[str, Any]]:
        rows = self.connection.execute("SELECT * FROM audit_records ORDER BY sequence").fetchall()
        return [{**dict(row), "detail": json.loads(row["detail"])} for row in rows]

    @staticmethod
    def _decode_remediation(value: dict[str, Any]) -> dict[str, Any]:
        result = dict(value)
        for key in ("request", "decision"):
            if isinstance(result.get(key), str):
                result[key] = json.loads(result[key])
        return result
