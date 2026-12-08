
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class AgentStructuredDecision(BaseModel):
    """Fixed-schema decision returned by the investigation LLM."""

    model_config = ConfigDict(extra="forbid")

    action: Literal["tool_call", "finish"]
    tool_name: Literal[
        "inspect_incident_metrics",
        "search_knowledge_base",
    ] | None

    start: str | None
    end: str | None
    step: str | None
    query: str | None
    limit: int | None

    @model_validator(mode="after")
    def validate_decision(self) -> "AgentStructuredDecision":
        """Validate the fields required for each decision type."""

        if self.action == "finish":
            if self.tool_name is not None:
                raise ValueError("A finish decision cannot specify a tool.")

            if any(
                value is not None
                for value in (
                    self.start,
                    self.end,
                    self.step,
                    self.query,
                    self.limit,
                )
            ):
                raise ValueError(
                    "A finish decision cannot contain tool arguments."
                )

        elif self.tool_name == "inspect_incident_metrics":
            if not self.start or not self.end:
                raise ValueError(
                    "Metric investigation requires start and end."
                )

            if self.query is not None or self.limit is not None:
                raise ValueError(
                    "Metric investigation cannot contain knowledge arguments."
                )

        elif self.tool_name == "search_knowledge_base":
            if not self.query:
                raise ValueError(
                    "Knowledge search requires a query."
                )

            if self.start is not None or self.end is not None or self.step is not None:
                raise ValueError(
                    "Knowledge search cannot contain metric arguments."
                )

        else:
            raise ValueError("A tool call requires a valid tool name.")

        return self


class AgentDecision(BaseModel):
    """Validated decision used by the investigation agent."""

    model_config = ConfigDict(extra="forbid")

    action: Literal["tool_call", "finish"]
    tool_name: str | None = None
    arguments: dict[str, object] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_decision(self) -> "AgentDecision":
        """Ensure the decision contains the required fields."""

        if self.action == "tool_call" and not self.tool_name:
            raise ValueError(
                "A tool name is required when requesting a tool call."
            )

        if self.action == "finish" and self.tool_name is not None:
            raise ValueError(
                "A tool name cannot be provided when finishing."
            )

        if self.action == "finish" and self.arguments:
            raise ValueError(
                "Tool arguments cannot be provided when finishing."
            )

        return self
