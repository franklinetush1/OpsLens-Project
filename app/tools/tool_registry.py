
from collections.abc import Callable
from typing import TypedDict

from pydantic import BaseModel

from app.tools.investigation_tools import (
    InvestigationTools,
    KnowledgeSearchToolInput,
    MetricsToolInput,
)
from app.tools.tool_result import ToolExecutionResult


class ToolDefinition(TypedDict):
    """Public description of an available investigation tool."""

    name: str
    description: str
    input_schema: dict[str, object]


ToolHandler = Callable[
    [dict[str, object]],
    ToolExecutionResult,
]


class RegisteredTool(TypedDict):
    """Internal representation of a registered tool."""

    definition: ToolDefinition
    input_model: type[BaseModel]
    handler: ToolHandler


class InvestigationToolRegistry:
    """Allowlisted registry for incident investigation tools."""

    def __init__(self, tools: InvestigationTools) -> None:
        self._tools: dict[str, RegisteredTool] = {}

        self.register(
            name="inspect_incident_metrics",
            description=(
                "Retrieve approved historical Prometheus metrics "
                "for an incident time range. Use this to examine "
                "request rate, p95 latency, HTTP 5xx rate and "
                "database connection usage."
            ),
            input_model=MetricsToolInput,
            handler=tools.inspect_incident_metrics,
        )

        self.register(
            name="search_knowledge_base",
            description=(
                "Search operational runbooks and historical "
                "incident knowledge for information relevant "
                "to the current investigation."
            ),
            input_model=KnowledgeSearchToolInput,
            handler=tools.search_knowledge_base,
        )

    def register(
        self,
        name: str,
        description: str,
        input_model: type[BaseModel],
        handler: ToolHandler,
    ) -> None:
        """Register an approved tool."""

        if not name.strip():
            raise ValueError("Tool name cannot be empty.")

        if name in self._tools:
            raise ValueError(f"Tool '{name}' is already registered.")

        definition: ToolDefinition = {
            "name": name,
            "description": description,
            "input_schema": input_model.model_json_schema(),
        }

        self._tools[name] = {
            "definition": definition,
            "input_model": input_model,
            "handler": handler,
        }

    def get_available_tools(self) -> list[ToolDefinition]:
        """Return public descriptions of registered tools."""

        return [
            registered_tool["definition"]
            for registered_tool in self._tools.values()
        ]

    def execute(
        self,
        name: str,
        arguments: dict[str, object],
    ) -> ToolExecutionResult:
        """Validate and execute an approved tool."""

        registered_tool = self._tools.get(name)

        if registered_tool is None:
            raise ValueError(
                f"Tool '{name}' is not approved for execution."
            )

        validated_arguments = (
            registered_tool["input_model"].model_validate(arguments)
        )

        validated_data = validated_arguments.model_dump(
            mode="python"
        )

        return registered_tool["handler"](validated_data)
