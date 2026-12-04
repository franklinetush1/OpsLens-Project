
from datetime import datetime, timezone

import httpx
import pytest

from app.integrations.prometheus_client import PrometheusClient


def create_prometheus_response() -> dict[str, object]:
    return {
        "status": "success",
        "data": {
            "resultType": "vector",
            "result": [
                {
                    "metric": {
                        "__name__": "payment_http_requests_total"
                    },
                    "value": [1764700000.0, "12.5"],
                }
            ],
        },
    }


def test_query_returns_parsed_observation() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/v1/query"
        assert request.url.params["query"] == "sum(up)"

        return httpx.Response(
            200,
            json=create_prometheus_response(),
        )

    client = PrometheusClient(
        base_url="http://prometheus:9090",
        transport=httpx.MockTransport(handler),
    )

    observations = client.query("sum(up)")

    assert len(observations) == 1
    assert observations[0]["value"] == 12.5
    assert observations[0]["metric"]["__name__"] == (
        "payment_http_requests_total"
    )
    assert observations[0]["timestamp"] == datetime.fromtimestamp(
        1764700000.0,
        tz=timezone.utc,
    )


def test_query_returns_empty_list_when_no_metrics_exist() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "status": "success",
                "data": {
                    "resultType": "vector",
                    "result": [],
                },
            },
        )

    client = PrometheusClient(
        transport=httpx.MockTransport(handler),
    )

    assert client.query("sum(up)") == []


def test_query_raises_for_http_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500)

    client = PrometheusClient(
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(httpx.HTTPStatusError):
        client.query("sum(up)")


def test_query_raises_for_network_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Prometheus unavailable")

    client = PrometheusClient(
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(httpx.ConnectError):
        client.query("sum(up)")


def test_query_rejects_unsuccessful_prometheus_response() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "status": "error",
                "data": {
                    "resultType": "vector",
                    "result": [],
                },
            },
        )

    client = PrometheusClient(
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(ValueError):
        client.query("sum(up)")


def test_query_rejects_malformed_response() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"unexpected": "response"},
        )

    client = PrometheusClient(
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises((KeyError, TypeError)):
        client.query("sum(up)")
