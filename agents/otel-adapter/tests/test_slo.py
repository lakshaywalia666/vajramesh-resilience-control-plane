from __future__ import annotations

import unittest

from otel_adapter.slo import evaluate


class SloEvaluationTest(unittest.TestCase):
    def test_histogram_average_is_used_when_max_is_absent(self) -> None:
        result = evaluate(
            "checkout.duration",
            {"count": 2, "sum": 600, "max": None},
            {"vajramesh.slo.name": "checkout-latency"},
        )

        assert result is not None
        self.assertEqual("slo.breached", result.event_type)
        self.assertEqual(300, result.evidence["evidence.observed_ms"])

    def test_unlabelled_metric_is_ignored(self) -> None:
        self.assertIsNone(evaluate("checkout.duration", {"max": 900}, {}))

    def test_error_rate_requires_a_valid_denominator(self) -> None:
        self.assertIsNone(
            evaluate(
                "checkout.errors",
                {"value": 1},
                {"vajramesh.slo.name": "checkout-error-rate", "vajramesh.slo.requests": 0},
            )
        )


if __name__ == "__main__":
    unittest.main()
