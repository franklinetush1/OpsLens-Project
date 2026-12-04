
import logging
from datetime import datetime
from typing import TypedDict

from app.integrations.prometheus_client import (
    MetricObservation,
    MetricRangeObservation,
    PrometheusClient,
    PrometheusQueryClient,
)


logger = logging.getLogger(__name__)


class MetricDefinition(TypedDict):
    name: str
    description: str
    query: str


class MetricInvestigationResult(TypedDict):
    name: str
    description: str
    observations: list[MetricObservation]
    error: str | None


class MetricRangeInvestigationResult(TypedDict):
    name: str
    description: str
    observations: list[MetricRangeObservation]
    error: str | None
    start: datetime
    end: datetime
    step: str


APPROVED_METRICS: tuple[MetricDefinition, ...] = (
    {
        "name": "request_rate",
        "description": "Total incoming payment service requests per second.",
        "query": "sum(rate(payment_http_requests_total[5m]))",
    },
    {
        "name": "p95_latency",
        "description": "95th percentile payment request duration in seconds.",
        "query": (
            "histogram_quantile(0.95, "
            "sum by (le) "
            "(rate(payment_http_request_duration_seconds_bucket[5m])))"
        ),
    },
    {
        "name": "http_5xx_rate",
        "description": "Payment service HTTP 5xx responses per second.",
        "query": (
            'sum(rate(payment_http_requests_total'
            '{http_response_status_code=~"5.."}[5m]))'
        ),
    },
    {
        "name": "database_used_connections",
        "description": "Number of database connections currently in use.",
        "query": 'sum(db_client_connections_usage{state="used"})',
    },
)


class MetricsInvestigationService:
    """Collect approved Prometheus metrics for incident investigation."""

    def __init__(
        self,
        prometheus_client: PrometheusQueryClient | None = None,
    ) -> None:
        self.prometheus_client = (
            prometheus_client or PrometheusClient()
        )

    def investigate(self) -> list[MetricInvestigationResult]:
        """Retrieve all approved operational metrics."""

        results: list[MetricInvestigationResult] = []

        for definition in APPROVED_METRICS:
            try:
                observations = self.prometheus_client.query(
                    definition["query"]
                )

                results.append(
                    {
                        "name": definition["name"],
                        "description": definition["description"],
                        "observations": observations,
                        "error": None,
                    }
                )

            except Exception as error:
                logger.exception(
                    "Failed to retrieve Prometheus metric: %s",
                    definition["name"],
                )

                results.append(
                    {
                        "name": definition["name"],
                        "description": definition["description"],
                        "observations": [],
                        "error": str(error),
                    }
                )

        return results

    def investigate_range(
        self,
        start: datetime,
        end: datetime,
        step: str = "30s",
    ) -> list[MetricRangeInvestigationResult]:
        """Retrieve historical metric observations for an incident."""

        results: list[MetricRangeInvestigationResult] = []

        for definition in APPROVED_METRICS:
            try:
                observations = self.prometheus_client.query_range(
                    promql=definition["query"],
                    start=start,
                    end=end,
                    step=step,
                )

                results.append(
                    {
                        "name": definition["name"],
                        "description": definition["description"],
                        "observations": observations,
                        "error": None,
                        "start": start,
                        "end": end,
                        "step": step,
                    }
                )

            except Exception as error:
                logger.exception(
                    "Failed to retrieve historical Prometheus "
                    "metric: %s",
                    definition["name"],
                )

                results.append(
                    {
                        "name": definition["name"],
                        "description": definition["description"],
                        "observations": [],
                        "error": str(error),
                        "start": start,
                        "end": end,
                        "step": step,
                    }
                )

        return results
