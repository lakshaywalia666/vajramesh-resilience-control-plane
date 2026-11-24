from __future__ import annotations

import unittest

from payment_service.telemetry import slo_metric_attributes


class TelemetryAttributeTest(unittest.TestCase):
    def test_metric_attributes_preserve_trace_and_slo_context(self) -> None:
        values = slo_metric_attributes("ab" * 16, "checkout-error-rate", requests=1)

        self.assertEqual("ab" * 16, values["vajramesh.correlation_key"])
        self.assertEqual("checkout-error-rate", values["vajramesh.slo.name"])
        self.assertEqual(1, values["vajramesh.slo.requests"])
        self.assertNotIn("vajramesh.event_type", values)


if __name__ == "__main__":
    unittest.main()
