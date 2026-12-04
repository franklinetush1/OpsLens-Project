
from datetime import datetime, timezone

from app.integrations.prometheus_client import (
    MetricObservation,
    PrometheusQueryClient,
)
from app.services.metrics_investigation_service import (
    APPROVED_METRICS,
    MetricsInvestigationService,
)


class FakePrometheusClient:
    def __init__(self) -> None:
        self.queries: list[str] = []

    def query(self, promql: str) -> list[MetricObservation]:
        self.queries.append(promql)

        return [
            {
                "query": promql,
                "metric": {"__name__": "test_metric"},
                "value": 10.0,
                "timestamp": datetime.now(timezone.utc),
            }
        ]


class FailingPrometheusClient:
    def query(self, promql: str) -> list[MetricObservation]:
        raise ConnectionError("Prometheus is unavailable")


def test_investigation_executes_all_approved_queries() -> None:
    fake_client = FakePrometheusClient()
    service = MetricsInvestigationService(fake_client)

    results = service.investigate()

    expected_queries = [
        definition["query"]
        for definition in APPROVED_METRICS
    ]

    assert fake_client.queries == expected_queries
    assert len(results) == len(APPROVED_METRICS)


def test_investigation_returns_metric_observations() -> None:
    service = MetricsInvestigationService(
        FakePrometheusClient()
    )

    results = service.investigate()

    assert all(result["error"] is None for result in results)
    assert all(
        len(result["observations"]) == 1
        for result in results
    )


def test_investigation_handles_prometheus_failure() -> None:
    failing_client: PrometheusQueryClient = (
        FailingPrometheusClient()
    )
    service = MetricsInvestigationService(failing_client)

    results = service.investigate()

    assert len(results) == len(APPROVED_METRICS)
    assert all(result["observations"] == [] for result in results)
    assert all(
        result["error"] == "Prometheus is unavailable"
        for result in results
    )
