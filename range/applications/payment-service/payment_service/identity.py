from __future__ import annotations

import hmac
import os
from collections.abc import Callable
from typing import Any


class WorkloadIdentityError(RuntimeError):
    """Raised when the workload cannot prove its expected SPIFFE identity."""


def expected_identity() -> str:
    return os.getenv(
        "VAJRAMESH_EXPECTED_SPIFFE_ID",
        "spiffe://vajramesh.local/ns/vajrarange/sa/payment-service",
    )


def verified_spiffe_id(client_factory: Callable[..., Any] | None = None) -> str:
    if client_factory is None:
        from spiffe import WorkloadApiClient

        client_factory = WorkloadApiClient

    try:
        with client_factory(default_timeout=5.0) as client:
            svid = client.fetch_x509_svid()
            actual = str(svid.spiffe_id)
    except Exception as exc:  # the endpoint must fail closed for all workload API errors
        raise WorkloadIdentityError("SPIFFE workload identity is unavailable") from exc

    expected = expected_identity()
    if not hmac.compare_digest(actual, expected):
        raise WorkloadIdentityError("SPIFFE workload identity does not match this service")
    return actual
