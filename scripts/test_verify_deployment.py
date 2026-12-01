"""Probe rollout behavior without waiting on a cloud deployment."""
import unittest
from unittest.mock import patch

import verify_deployment


class DeploymentProbeTests(unittest.TestCase):
    def test_healthy_but_anonymous_service_never_passes(self):
        with (
            patch("sys.argv", ["verify", "https://example.invalid"]),
            patch.object(verify_deployment.time, "sleep"),
            patch.object(verify_deployment, "request", return_value=(200, {"status": "healthy"})),
            self.assertRaisesRegex(SystemExit, "authentication enforced"),
        ):
            verify_deployment.main()

    def test_traffic_propagation_retries_and_then_verifies_billing_and_evaluations(self):
        listing_calls = 0

        def request(url, payload=None, token=None):
            nonlocal listing_calls
            if url.endswith("/readyz"):
                return 200, {"status": "healthy"}
            if url.endswith("/metrics"):
                return 401, {}
            if url.endswith("/demo/session"):
                return 200, {"access_token": "synthetic-test-token"}
            if url.endswith("/demo/evaluations"):
                return 200, {"passed": 12, "total": 12}
            if payload["method"] == "tools/list":
                listing_calls += 1
                return (200 if listing_calls <= 2 else 401), {}
            self.assertEqual(token, "synthetic-test-token")
            return 200, {"result": {"structuredContent": {"total_outstanding": "63.00"}}}

        with (
            patch("sys.argv", ["verify", "https://example.invalid", "--demo"]),
            patch.object(verify_deployment.time, "sleep") as sleep,
            patch.object(verify_deployment, "request", side_effect=request),
        ):
            verify_deployment.main()
            sleep.assert_called_once_with(5)
        self.assertEqual(listing_calls, 4)


if __name__ == "__main__":
    unittest.main()
