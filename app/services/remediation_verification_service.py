
import logging
from datetime import datetime, timedelta, timezone
from typing import TypedDict

from app.services.metrics_investigation_service import (
    MetricsInvestigationService,
)


logger = logging.getLogger(__name__)

VERIFICATION_WINDOW = timedelta(minutes=10)
VERIFICATION_STEP = "2m"
MINIMUM_SAMPLES = 2


class MetricSummary(TypedDict):
    metric: str
    description: str
    sample_count: int
    first_value: float
    latest_value: float
    minimum_value: float
    maximum_value: float
    average_value: float


class ThresholdEvaluation(TypedDict):
    metric: str
    maximum_observed: float | None
    allowed_maximum: float
    passed: bool | None
    reason: str | None


class VerificationResult(TypedDict):
    outcome: str
    window_start: datetime
    window_end: datetime
    sampling_interval: str
    metrics: list[MetricSummary]
    evaluations: list[ThresholdEvaluation]
    errors: dict[str, str]
    explanation: str


class RemediationVerificationService:
    """Verify remediation using post-implementation Prometheus metrics."""

    THRESHOLD_METRICS: dict[str, str] = {
        "max_p95_latency_seconds": "p95_latency",
        "max_http_5xx_rate": "http_5xx_rate",
        "max_database_used_connections": "database_used_connections",
    }

    def __init__(
        self,
        metrics_service: MetricsInvestigationService | None = None,
    ) -> None:
        self.metrics_service = (
            metrics_service or MetricsInvestigationService()
        )

    def verify(
        self,
        implemented_at: datetime,
        thresholds: dict[str, float | None],
        now: datetime | None = None,
    ) -> VerificationResult:
        """Evaluate recovery after collecting sufficient telemetry."""

        verification_end = now or datetime.now(timezone.utc)

        if implemented_at.utcoffset() is None:
            raise ValueError("Implementation timestamp must be timezone-aware")

        if verification_end.utcoffset() is None:
            raise ValueError("Verification timestamp must be timezone-aware")

        implemented_at = implemented_at.astimezone(timezone.utc)
        verification_end = verification_end.astimezone(timezone.utc)

        elapsed_time = verification_end - implemented_at

        if elapsed_time < VERIFICATION_WINDOW:
            raise ValueError(
                "At least 10 minutes must elapse after implementation "
                "before recovery can be verified"
            )

        if not any(value is not None for value in thresholds.values()):
            raise ValueError("At least one recovery threshold is required")

        verification_start = implemented_at

        range_results = self.metrics_service.investigate_range(
            start=verification_start,
            end=verification_end,
            step=VERIFICATION_STEP,
        )

        metric_summaries: list[MetricSummary] = []
        metric_errors: dict[str, str] = {}

        for result in range_results:
            metric_name = result["name"]

            if result["error"] is not None:
                metric_errors[metric_name] = result["error"]
                continue

            values: list[float] = []

            for observation in result["observations"]:
                for sample in observation["samples"]:
                    values.append(sample["value"])

            if not values:
                metric_errors[metric_name] = (
                    "Prometheus returned no samples for this metric"
                )
                continue

            metric_summaries.append(
                {
                    "metric": metric_name,
                    "description": result["description"],
                    "sample_count": len(values),
                    "first_value": values[0],
                    "latest_value": values[-1],
                    "minimum_value": min(values),
                    "maximum_value": max(values),
                    "average_value": sum(values) / len(values),
                }
            )

        summary_by_name = {
            summary["metric"]: summary
            for summary in metric_summaries
        }

        evaluations: list[ThresholdEvaluation] = []
        has_failed_threshold = False
        has_inconclusive_threshold = False

        for threshold_name, metric_name in self.THRESHOLD_METRICS.items():
            allowed_maximum = thresholds.get(threshold_name)

            if allowed_maximum is None:
                continue

            summary = summary_by_name.get(metric_name)

            if summary is None:
                has_inconclusive_threshold = True
                evaluations.append(
                    {
                        "metric": metric_name,
                        "maximum_observed": None,
                        "allowed_maximum": allowed_maximum,
                        "passed": None,
                        "reason": metric_errors.get(
                            metric_name,
                            "No usable observations were collected",
                        ),
                    }
                )
                continue

            if summary["sample_count"] < MINIMUM_SAMPLES:
                has_inconclusive_threshold = True
                evaluations.append(
                    {
                        "metric": metric_name,
                        "maximum_observed": summary["maximum_value"],
                        "allowed_maximum": allowed_maximum,
                        "passed": None,
                        "reason": (
                            f"Only {summary['sample_count']} sample(s) "
                            "were collected; at least 2 are required"
                        ),
                    }
                )
                continue

            passed = summary["maximum_value"] <= allowed_maximum

            if not passed:
                has_failed_threshold = True

            evaluations.append(
                {
                    "metric": metric_name,
                    "maximum_observed": summary["maximum_value"],
                    "allowed_maximum": allowed_maximum,
                    "passed": passed,
                    "reason": None,
                }
            )

        if has_failed_threshold:
            outcome = "unresolved"
            explanation = (
                "At least one configured recovery threshold was exceeded."
            )
        elif has_inconclusive_threshold:
            outcome = "inconclusive"
            explanation = (
                "Recovery could not be fully evaluated because one or "
                "more required metrics had insufficient or missing data."
            )
        else:
            outcome = "recovered"
            explanation = (
                "All configured recovery thresholds passed across the "
                "observation window."
            )

        return {
            "outcome": outcome,
            "window_start": verification_start,
            "window_end": verification_end,
            "sampling_interval": VERIFICATION_STEP,
            "metrics": metric_summaries,
            "evaluations": evaluations,
            "errors": metric_errors,
            "explanation": explanation,
        }
