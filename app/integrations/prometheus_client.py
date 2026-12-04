
import math
import os
from datetime import datetime, timezone
from typing import Protocol, TypedDict

import httpx


class PrometheusMetric(TypedDict):
    metric: dict[str, str]
    value: list[str | float]


class PrometheusRangeMetric(TypedDict):
    metric: dict[str, str]
    values: list[list[str | float]]


class PrometheusResponseData(TypedDict):
    resultType: str
    result: list[PrometheusMetric]


class PrometheusRangeResponseData(TypedDict):
    resultType: str
    result: list[PrometheusRangeMetric]


class PrometheusResponse(TypedDict):
    status: str
    data: PrometheusResponseData


class PrometheusRangeResponse(TypedDict):
    status: str
    data: PrometheusRangeResponseData


class MetricObservation(TypedDict):
    query: str
    metric: dict[str, str]
    value: float
    timestamp: datetime


class MetricSample(TypedDict):
    value: float
    timestamp: datetime


class MetricRangeObservation(TypedDict):
    query: str
    metric: dict[str, str]
    samples: list[MetricSample]


class PrometheusQueryClient(Protocol):
    """Interface for components that execute Prometheus queries."""

    def query(self, promql: str) -> list[MetricObservation]:
        """Execute an instant query and return its observations."""
        ...

    def query_range(
        self,
        promql: str,
        start: datetime,
        end: datetime,
        step: str = "30s",
    ) -> list[MetricRangeObservation]:
        """Execute a range query and return timestamped observations."""
        ...


class PrometheusClient:
    """Client for querying the Prometheus HTTP API."""

    def __init__(
        self,
        base_url: str | None = None,
        timeout: float = 10.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.base_url = (
            base_url
            or os.getenv("PROMETHEUS_URL", "http://localhost:9090")
        ).rstrip("/")
        self.timeout = timeout
        self.transport = transport

    @staticmethod
    def _validate_datetime(value: datetime, field_name: str) -> None:
        """Ensure a datetime has timezone information."""

        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError(
                f"{field_name} must be timezone-aware."
            )

    def query(self, promql: str) -> list[MetricObservation]:
        """Execute an instant PromQL query and parse its results."""

        url = f"{self.base_url}/api/v1/query"

        with httpx.Client(
            timeout=self.timeout,
            transport=self.transport,
        ) as client:
            response = client.get(
                url,
                params={"query": promql},
            )
            response.raise_for_status()

        payload: PrometheusResponse = response.json()

        if payload["status"] != "success":
            raise ValueError(
                "Prometheus returned an unsuccessful query."
            )

        observations: list[MetricObservation] = []

        for result in payload["data"]["result"]:
            raw_timestamp, raw_value = result["value"]
            numeric_value = float(raw_value)

            if not math.isfinite(numeric_value):
                continue

            observations.append(
                {
                    "query": promql,
                    "metric": result["metric"],
                    "value": numeric_value,
                    "timestamp": datetime.fromtimestamp(
                        float(raw_timestamp),
                        tz=timezone.utc,
                    ),
                }
            )

        return observations

    def query_range(
        self,
        promql: str,
        start: datetime,
        end: datetime,
        step: str = "30s",
    ) -> list[MetricRangeObservation]:
        """Execute a historical PromQL range query."""

        self._validate_datetime(start, "start")
        self._validate_datetime(end, "end")

        if end <= start:
            raise ValueError("end must be later than start.")

        if not step.strip():
            raise ValueError("step cannot be empty.")

        url = f"{self.base_url}/api/v1/query_range"

        query_parameters = {
            "query": promql,
            "start": start.astimezone(timezone.utc).isoformat(),
            "end": end.astimezone(timezone.utc).isoformat(),
            "step": step,
        }

        with httpx.Client(
            timeout=self.timeout,
            transport=self.transport,
        ) as client:
            response = client.get(
                url,
                params=query_parameters,
            )
            response.raise_for_status()

        payload: PrometheusRangeResponse = response.json()

        if payload["status"] != "success":
            raise ValueError(
                "Prometheus returned an unsuccessful range query."
            )

        observations: list[MetricRangeObservation] = []

        for result in payload["data"]["result"]:
            samples: list[MetricSample] = []

            for raw_timestamp, raw_value in result["values"]:
                numeric_value = float(raw_value)

                if not math.isfinite(numeric_value):
                    continue

                samples.append(
                    {
                        "value": numeric_value,
                        "timestamp": datetime.fromtimestamp(
                            float(raw_timestamp),
                            tz=timezone.utc,
                        ),
                    }
                )

            observations.append(
                {
                    "query": promql,
                    "metric": result["metric"],
                    "samples": samples,
                }
            )

        return observations
