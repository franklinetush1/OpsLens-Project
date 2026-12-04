
from time import perf_counter

from fastapi import FastAPI, Request
from opentelemetry import metrics, trace
from opentelemetry.exporter.otlp.proto.grpc.metric_exporter import (
    OTLPMetricExporter,
)
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import (
    OTLPSpanExporter,
)
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from starlette.middleware.base import RequestResponseEndpoint
from starlette.responses import Response

from app.database import engine


def configure_telemetry() -> None:
    resource = Resource.create(
        {
            "service.name": "payment-service",
            "service.version": "0.1.0",
            "deployment.environment": "development",
        }
    )

    metric_exporter = OTLPMetricExporter(
        endpoint="http://otel-collector:4317",
        insecure=True,
    )

    metric_reader = PeriodicExportingMetricReader(
        exporter=metric_exporter,
        export_interval_millis=5000,
    )

    meter_provider = MeterProvider(
        resource=resource,
        metric_readers=[metric_reader],
    )
    metrics.set_meter_provider(meter_provider)

    tracer_provider = TracerProvider(resource=resource)
    tracer_provider.add_span_processor(
        BatchSpanProcessor(
            OTLPSpanExporter(
                endpoint="http://otel-collector:4317",
                insecure=True,
            )
        )
    )
    trace.set_tracer_provider(tracer_provider)

    SQLAlchemyInstrumentor().instrument(
        engine=engine,
        enable_commenter=True,
    )


def instrument_application(application: FastAPI) -> None:
    FastAPIInstrumentor.instrument_app(application)

    meter = metrics.get_meter("opslens.payment_service")

    request_counter = meter.create_counter(
        name="payment_http_requests",
        description="Number of HTTP requests received by the payment service",
        unit="{request}",
    )

    request_duration = meter.create_histogram(
        name="payment_http_request_duration",
        description="Duration of HTTP requests handled by the payment service",
        unit="s",
    )

    @application.middleware("http")
    async def record_http_metrics(
        request: Request,
        call_next: RequestResponseEndpoint,
    ) -> Response:
        start_time = perf_counter()
        status_code = 500

        try:
            response = await call_next(request)
            status_code = response.status_code
            return response
        finally:
            duration = perf_counter() - start_time

            attributes = {
                "http.request.method": request.method,
                "http.response.status_code": status_code,
            }

            request_counter.add(1, attributes=attributes)
            request_duration.record(duration, attributes=attributes)
