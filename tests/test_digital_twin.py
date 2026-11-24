from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from vajramesh.service import VajraMeshService
from vajramesh.store import Store


OBSERVED_AT = "2026-08-06T08:00:00Z"


def topology_observation() -> dict:
    nodes = [
        {
            "node_id": "cluster:gateway-lab",
            "kind": "cluster",
            "name": "gateway-lab",
            "observed_at": OBSERVED_AT,
        },
        {
            "node_id": "datastore:vajrarange:postgresql",
            "kind": "datastore",
            "name": "postgresql",
            "cluster": "gateway-lab",
            "namespace": "vajrarange",
            "observed_at": OBSERVED_AT,
        },
        {
            "node_id": "service:vajrarange:payment-service",
            "kind": "service",
            "name": "payment-service",
            "cluster": "gateway-lab",
            "namespace": "vajrarange",
            "observed_at": OBSERVED_AT,
            "attributes": {"journey": "checkout"},
        },
        {
            "node_id": "journey:checkout",
            "kind": "customer_journey",
            "name": "checkout",
            "observed_at": OBSERVED_AT,
        },
    ]
    edges = [
        {
            "source": "service:vajrarange:payment-service",
            "target": "datastore:vajrarange:postgresql",
            "relationship": "depends_on",
            "impact_direction": "target_to_source",
            "observed_at": OBSERVED_AT,
        },
        {
            "source": "journey:checkout",
            "target": "service:vajrarange:payment-service",
            "relationship": "depends_on",
            "impact_direction": "target_to_source",
            "observed_at": OBSERVED_AT,
        },
        {
            "source": "service:vajrarange:payment-service",
            "target": "cluster:gateway-lab",
            "relationship": "deployed_to",
            "impact_direction": "target_to_source",
            "observed_at": OBSERVED_AT,
        },
        {
            "source": "service:vajrarange:payment-service",
            "target": "cluster:gateway-lab",
            "relationship": "emits_to",
            "impact_direction": "none",
            "observed_at": OBSERVED_AT,
        },
    ]
    return {"nodes": nodes, "edges": edges}


def multicluster_observation() -> dict:
    observation = topology_observation()
    observation["nodes"].extend(
        [
            {
                "node_id": "cluster:edge-lab",
                "kind": "cluster",
                "name": "edge-lab",
                "cluster": "edge-lab",
                "observed_at": OBSERVED_AT,
            },
            {
                "node_id": "service:vajraedge:cluster-heartbeat",
                "kind": "service",
                "name": "cluster-heartbeat",
                "cluster": "edge-lab",
                "namespace": "vajraedge",
                "observed_at": OBSERVED_AT,
            },
            {
                "node_id": "journey:edge-checkout",
                "kind": "customer_journey",
                "name": "edge-checkout",
                "cluster": "edge-lab",
                "observed_at": OBSERVED_AT,
            },
        ]
    )
    observation["edges"].extend(
        [
            {
                "source": "cluster:edge-lab",
                "target": "cluster:gateway-lab",
                "relationship": "peered_with",
                "impact_direction": "none",
                "observed_at": OBSERVED_AT,
            },
            {
                "source": "service:vajraedge:cluster-heartbeat",
                "target": "cluster:edge-lab",
                "relationship": "deployed_to",
                "impact_direction": "target_to_source",
                "observed_at": OBSERVED_AT,
            },
            {
                "source": "journey:edge-checkout",
                "target": "service:vajraedge:cluster-heartbeat",
                "relationship": "depends_on",
                "impact_direction": "target_to_source",
                "observed_at": OBSERVED_AT,
            },
        ]
    )
    return observation


class DigitalTwinTest(unittest.TestCase):
    def setUp(self) -> None:
        self.store = Store(":memory:")
        self.service = VajraMeshService(self.store)

    def tearDown(self) -> None:
        self.store.close()

    def test_topology_ingestion_is_persisted_and_idempotent(self) -> None:
        first = self.service.ingest_topology(topology_observation())
        second = self.service.ingest_topology(topology_observation())
        graph = self.store.topology()

        self.assertEqual(
            {"received": 4, "created": 4, "updated": 0, "unchanged": 0, "stale": 0},
            first["nodes"],
        )
        self.assertEqual(
            {"received": 4, "created": 4, "updated": 0, "unchanged": 0, "stale": 0},
            first["edges"],
        )
        self.assertEqual(
            {"received": 4, "created": 0, "updated": 0, "unchanged": 4, "stale": 0},
            second["nodes"],
        )
        self.assertEqual(
            {"received": 4, "created": 0, "updated": 0, "unchanged": 4, "stale": 0},
            second["edges"],
        )
        self.assertEqual(4, len(graph["nodes"]))
        self.assertEqual(4, len(graph["edges"]))
        self.assertTrue(all(edge["edge_id"].startswith("edge_") for edge in graph["edges"]))
        self.assertEqual(
            ["topology.observed", "topology.observed"],
            [record["action"] for record in self.store.audit_records()],
        )

    def test_blast_radius_is_directional_cycle_safe_and_depth_bounded(self) -> None:
        self.service.ingest_topology(topology_observation())

        database = self.service.blast_radius("datastore:vajrarange:postgresql")
        self.assertEqual(2, database["affected_count"])
        self.assertEqual({"customer_journey": 1, "service": 1}, database["affected_by_kind"])
        self.assertEqual(
            [
                "datastore:vajrarange:postgresql",
                "service:vajrarange:payment-service",
                "journey:checkout",
            ],
            database["affected"][1]["path"],
        )

        cluster = self.service.blast_radius("cluster:gateway-lab", max_depth=1)
        self.assertEqual(1, cluster["affected_count"])
        self.assertEqual("service:vajrarange:payment-service", cluster["affected"][0]["node"]["node_id"])
        self.assertEqual(0, self.service.blast_radius("journey:checkout")["affected_count"])
        payment = self.service.blast_radius("service:vajrarange:payment-service")
        self.assertEqual(["journey:checkout"], [item["node"]["node_id"] for item in payment["affected"]])

    def test_perfect_blast_radius_evaluation_is_persisted_and_audited(self) -> None:
        self.service.ingest_topology(topology_observation())

        evaluation = self.service.evaluate_blast_radius(
            {
                "scenario": "payment_outage",
                "root_node_id": "service:vajrarange:payment-service",
                "max_depth": 2,
                "observed_affected": ["journey:checkout"],
                "observed_at": "2026-08-06T08:05:00Z",
            }
        )

        self.assertTrue(evaluation["evaluation_id"].startswith("eval_"))
        self.assertEqual(["journey:checkout"], evaluation["predicted_affected"])
        self.assertEqual(1.0, evaluation["accuracy"])
        self.assertEqual(1.0, evaluation["precision"])
        self.assertEqual(1.0, evaluation["recall"])
        self.assertEqual(1.0, evaluation["f1"])
        self.assertTrue(evaluation["exact_match"])
        self.assertEqual(evaluation, self.store.topology_evaluations()[0])
        self.assertEqual(
            "topology.blast_radius_evaluated",
            self.store.audit_records()[-1]["action"],
        )

    def test_partial_evaluation_metrics_and_unknown_observation_fail_closed(self) -> None:
        self.service.ingest_topology(topology_observation())
        evaluation = self.service.evaluate_blast_radius(
            {
                "scenario": "database_outage",
                "root_node_id": "datastore:vajrarange:postgresql",
                "max_depth": 2,
                "observed_affected": ["service:vajrarange:payment-service"],
                "observed_at": "2026-08-06T08:05:00Z",
            }
        )
        self.assertEqual(0.5, evaluation["accuracy"])
        self.assertEqual(0.5, evaluation["precision"])
        self.assertEqual(1.0, evaluation["recall"])
        self.assertAlmostEqual(2 / 3, evaluation["f1"])
        self.assertEqual(["journey:checkout"], evaluation["false_positives"])
        self.assertFalse(evaluation["exact_match"])

        with self.assertRaisesRegex(ValueError, "unknown nodes: service:missing"):
            self.service.evaluate_blast_radius(
                {
                    "scenario": "invalid_observation",
                    "root_node_id": "service:vajrarange:payment-service",
                    "max_depth": 2,
                    "observed_affected": ["service:missing"],
                    "observed_at": "2026-08-06T08:06:00Z",
                }
            )
        self.assertEqual(1, len(self.store.topology_evaluations()))

    def test_second_logical_cluster_has_an_isolated_scored_blast_radius(self) -> None:
        self.service.ingest_topology(multicluster_observation())

        edge_cluster = self.service.blast_radius("cluster:edge-lab", max_depth=2)
        self.assertEqual(
            [
                "service:vajraedge:cluster-heartbeat",
                "journey:edge-checkout",
            ],
            [item["node"]["node_id"] for item in edge_cluster["affected"]],
        )
        gateway = self.service.blast_radius("cluster:gateway-lab", max_depth=2)
        self.assertNotIn(
            "service:vajraedge:cluster-heartbeat",
            [item["node"]["node_id"] for item in gateway["affected"]],
        )

        evaluation = self.service.evaluate_blast_radius(
            {
                "scenario": "edge_cluster_outage",
                "root_node_id": "cluster:edge-lab",
                "max_depth": 2,
                "observed_affected": [
                    "service:vajraedge:cluster-heartbeat",
                    "journey:edge-checkout",
                ],
                "observed_at": "2026-08-06T08:05:00Z",
            }
        )
        self.assertTrue(evaluation["exact_match"])
        self.assertEqual(1.0, evaluation["accuracy"])
        self.assertEqual([], evaluation["false_positives"])
        self.assertEqual([], evaluation["false_negatives"])

    def test_evaluations_are_included_in_verified_sqlite_backups(self) -> None:
        self.store.close()
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source.db"
            backup = Path(directory) / "backup.db"
            restore = Path(directory) / "restore.db"
            self.store = Store(source)
            self.service = VajraMeshService(self.store)
            self.service.ingest_topology(topology_observation())
            self.service.evaluate_blast_radius(
                {
                    "scenario": "payment_outage",
                    "root_node_id": "service:vajrarange:payment-service",
                    "max_depth": 2,
                    "observed_affected": ["journey:checkout"],
                    "observed_at": "2026-08-06T08:05:00Z",
                }
            )
            summary = self.store.backup_to(backup)
            verified = Store.verify_restore(backup, restore)
            self.assertEqual(1, summary["tables"]["topology_evaluations"])
            self.assertTrue(verified["equivalent"])
            self.store.close()
            self.store = Store(":memory:")
            self.service = VajraMeshService(self.store)

    def test_unknown_edge_endpoint_rolls_back_the_whole_observation(self) -> None:
        invalid = topology_observation()
        invalid["edges"][0]["target"] = "datastore:missing"
        with self.assertRaisesRegex(ValueError, "unknown nodes: datastore:missing"):
            self.service.ingest_topology(invalid)
        self.assertEqual({"nodes": [], "edges": []}, self.store.topology())
        self.assertEqual([], self.store.audit_records())

    def test_stale_observation_cannot_overwrite_newer_topology(self) -> None:
        current = topology_observation()
        current["nodes"][2]["attributes"] = {"version": "current"}
        self.service.ingest_topology(current)
        stale = topology_observation()
        stale["nodes"] = [dict(stale["nodes"][2])]
        stale["nodes"][0]["observed_at"] = "2026-08-06T07:59:00Z"
        stale["nodes"][0]["attributes"] = {"version": "stale"}
        stale["edges"] = []

        result = self.service.ingest_topology(stale)
        control_plane = next(
            node
            for node in self.store.topology()["nodes"]
            if node["node_id"] == "service:vajrarange:payment-service"
        )
        self.assertEqual(1, result["nodes"]["stale"])
        self.assertEqual({"version": "current"}, control_plane["attributes"])

    def test_invalid_direction_depth_and_unknown_node_fail_closed(self) -> None:
        invalid = topology_observation()
        invalid["edges"][0]["impact_direction"] = "guess"
        with self.assertRaisesRegex(ValueError, "impact_direction"):
            self.service.ingest_topology(invalid)
        with self.assertRaisesRegex(ValueError, "max_depth"):
            self.service.blast_radius("cluster:gateway-lab", max_depth=9)
        with self.assertRaisesRegex(LookupError, "not found"):
            self.service.blast_radius("cluster:missing")


if __name__ == "__main__":
    unittest.main()
