
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class AgentDecision(BaseModel):
    """Validated decision returned by the investigation LLM."""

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
