from __future__ import annotations

import unittest

from falco_adapter.mapping import AlertRejected, PodIdentity, canonical_event


class Resolver:
    def resolve(self, namespace: str, pod_name: str, expected_uid: str) -> PodIdentity:
        return PodIdentity(
            uid=expected_uid,
            service_account="runtime-probe",
            service="runtime-probe",
        )


def alert(**overrides: object) -> dict[str, object]:
    value: dict[str, object] = {
        "time": "2026-08-06T10:00:00.123456Z",
        "rule": "VajraRange Sensitive File Read",
        "priority": "Warning",
        "output_fields": {
            "evt.num": "42",
            "fd.name": "/var/run/vajrarange/decoy/credential",
            "k8s.ns.name": "vajrarange",
            "k8s.pod.name": "runtime-probe-abc",
            "k8s.pod.uid": "7f7d20d8-3df3-4ac5-8f45-5f9a684b7f47",
            "proc.name": "cat",
        },
    }
    value.update(overrides)
    return value


class MappingTests(unittest.TestCase):
    def test_maps_verified_runtime_evidence_to_canonical_event(self) -> None:
        event = canonical_event(alert(), Resolver())
        self.assertEqual(event["event_type"], "security.secret_access")
        self.assertEqual(event["service"], "runtime-probe")
        self.assertEqual(
            event["workload_identity"],
            "spiffe://vajramesh.local/ns/vajrarange/sa/runtime-probe",
        )
        self.assertIs(event["attributes"]["identity_verified"], True)
        self.assertEqual(event["attributes"]["identity_verifier"], "kubernetes-api")
        self.assertTrue(str(event["event_id"]).startswith("evt_falco_"))

    def test_mapping_is_idempotent_for_the_same_falco_event(self) -> None:
        self.assertEqual(
            canonical_event(alert(), Resolver())["event_id"],
            canonical_event(alert(), Resolver())["event_id"],
        )

    def test_rejects_rules_outside_the_allowlist(self) -> None:
        with self.assertRaisesRegex(AlertRejected, "allowlisted"):
            canonical_event(alert(rule="Read sensitive file untrusted"), Resolver())

    def test_rejects_events_outside_the_range_namespace(self) -> None:
        value = alert()
        value["output_fields"] = {**value["output_fields"], "k8s.ns.name": "default"}
        with self.assertRaisesRegex(AlertRejected, "outside VajraRange"):
            canonical_event(value, Resolver())

    def test_rejects_a_pod_uid_mismatch(self) -> None:
        class WrongResolver:
            def resolve(self, *_: str) -> PodIdentity:
                return PodIdentity(uid="different", service_account="runtime-probe", service="probe")

        with self.assertRaisesRegex(AlertRejected, "UID"):
            canonical_event(alert(), WrongResolver())
