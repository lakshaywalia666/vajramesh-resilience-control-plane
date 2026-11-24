from __future__ import annotations

import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from payment_service.identity import WorkloadIdentityError, verified_spiffe_id


EXPECTED = "spiffe://vajramesh.local/ns/vajrarange/sa/payment-service"


class FakeClient:
    def __init__(self, identity: str = EXPECTED, error: Exception | None = None, **_: object) -> None:
        self.identity = identity
        self.error = error

    def __enter__(self) -> "FakeClient":
        return self

    def __exit__(self, *_: object) -> None:
        return None

    def fetch_x509_svid(self) -> SimpleNamespace:
        if self.error:
            raise self.error
        return SimpleNamespace(spiffe_id=self.identity)


class WorkloadIdentityTests(unittest.TestCase):
    def test_returns_only_the_expected_spiffe_id(self) -> None:
        with patch.dict(os.environ, {"VAJRAMESH_EXPECTED_SPIFFE_ID": EXPECTED}):
            self.assertEqual(verified_spiffe_id(FakeClient), EXPECTED)

    def test_rejects_an_identity_for_another_service(self) -> None:
        def wrong_client(**kwargs: object) -> FakeClient:
            return FakeClient("spiffe://vajramesh.local/ns/vajrarange/sa/other", **kwargs)

        with self.assertRaisesRegex(WorkloadIdentityError, "does not match"):
            verified_spiffe_id(wrong_client)

    def test_fails_closed_when_the_workload_api_is_unavailable(self) -> None:
        def unavailable_client(**kwargs: object) -> FakeClient:
            return FakeClient(error=OSError("socket missing"), **kwargs)

        with self.assertRaisesRegex(WorkloadIdentityError, "unavailable"):
            verified_spiffe_id(unavailable_client)
