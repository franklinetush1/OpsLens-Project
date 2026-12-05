
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class GrafanaAlert(BaseModel):
    model_config = ConfigDict(extra="ignore")

    status: Literal["firing", "resolved"]
    labels: dict[str, str] = Field(default_factory=dict)
    annotations: dict[str, str] = Field(default_factory=dict)
    startsAt: datetime
    endsAt: datetime | None = None
    fingerprint: str = Field(min_length=1, max_length=255)

    @field_validator("startsAt", "endsAt")
    @classmethod
    def validate_timestamp_timezone(
        cls,
        value: datetime | None,
    ) -> datetime | None:
        if value is not None and value.utcoffset() is None:
            raise ValueError("Grafana timestamps must include a timezone.")

        return value


class GrafanaWebhookPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    receiver: str | None = None
    status: Literal["firing", "resolved"]
    alerts: list[GrafanaAlert] = Field(min_length=1)


class GrafanaAlertResult(BaseModel):
    fingerprint: str
    status: Literal["created", "duplicate", "resolved", "ignored"]
    incident_id: str | None = None


class GrafanaWebhookResponse(BaseModel):
    results: list[GrafanaAlertResult]
