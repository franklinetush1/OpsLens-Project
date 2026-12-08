
import json
from dataclasses import dataclass, field
from datetime import datetime

from app.schemas.knowledge import RetrievedKnowledgeChunk
from app.services.llm_service import LLMService
from app.services.metrics_investigation_service import (
    MetricRangeInvestigationResult,
)
from app.tools.tool_registry import InvestigationToolRegistry
from app.tools.tool_result import ToolExecutionResult
from app.agents.schemas import AgentDecision, AgentStructuredDecision


MAX_TOOL_CALLS = 3
MAX_INVALID_DECISIONS = 2



SYSTEM_PROMPT = """
You are the investigation agent for OpsLens, an AI-powered
backend incident investigation platform.

Your responsibility is to collect relevant operational evidence
using the approved investigation tools.

You do not diagnose the final root cause. A separate investigator
will analyse the evidence you collect.

AVAILABLE ACTIONS:

1. tool_call:
   Request execution of one available investigation tool.

2. finish:
   Stop evidence collection.

RESPONSE STRUCTURE:

You must return a structured decision with these fields:
- action
- tool_name
- start
- end
- step
- query
- limit

For a metric investigation:
- action = "tool_call"
- tool_name = "inspect_incident_metrics"
- start and end must contain timezone-aware timestamps.
- step should contain the requested sampling interval.
- query and limit must be null.

For a knowledge search:
- action = "tool_call"
- tool_name = "search_knowledge_base"
- query must contain the search query.
- limit should contain the requested result limit.
- start, end and step must be null.

To finish:
- action = "finish"
- tool_name must be null.
- start, end, step, query and limit must all be null.

INVESTIGATION RULES:

- Only call tools listed in the available tools section.
- Never invent tool names or arguments.
- Inspect historical metrics around the incident occurrence time.
- Search the knowledge base for relevant runbooks and previous incidents.
- Do not repeat a tool call with identical arguments.
- Review previous tool results before deciding what to investigate next.
- Prefer collecting both metrics and knowledge evidence when relevant.
- Stop when sufficient evidence has been collected or no useful
  additional investigation is possible.
- Never recommend or execute remediation actions.
- Never claim that a tool succeeded unless its result is provided.
"""



@dataclass
class InvestigationAgentResult:
    """Collected evidence and execution history from the agent."""

    metrics: list[MetricRangeInvestigationResult] = field(
        default_factory=list
    )
    knowledge_chunks: list[RetrievedKnowledgeChunk] = field(
        default_factory=list
    )
    tool_history: list[dict[str, object]] = field(
        default_factory=list
    )
    completed: bool = False


class InvestigationAgent:
    """Execute bounded, allowlisted investigation tool calls."""

    def __init__(
        self,
        llm_service: LLMService,
        tool_registry: InvestigationToolRegistry,
        max_tool_calls: int = MAX_TOOL_CALLS,
    ) -> None:
        if max_tool_calls < 1:
            raise ValueError(
                "Maximum tool calls must be greater than zero."
            )

        self._llm_service = llm_service
        self._tool_registry = tool_registry
        self._max_tool_calls = max_tool_calls

    
    def investigate(
        self,
        incident_context: str,
        start: datetime,
        end: datetime,
        step: str = "30s",
    ) -> InvestigationAgentResult:
        """Collect evidence using bounded LLM-directed tool calls."""

        if not incident_context.strip():
            raise ValueError("Incident context cannot be empty.")

        if start.tzinfo is None or start.utcoffset() is None:
            raise ValueError("Start time must be timezone-aware.")

        if end.tzinfo is None or end.utcoffset() is None:
            raise ValueError("End time must be timezone-aware.")

        if end <= start:
            raise ValueError("End time must be later than start time.")

        result = InvestigationAgentResult()
        executed_calls: set[str] = set()
        invalid_decisions = 0

        available_tools = self._tool_registry.get_available_tools()

        conversation_context: list[dict[str, object]] = []

        for _ in range(self._max_tool_calls):
            user_prompt = self._build_user_prompt(
                incident_context=incident_context,
                start=start,
                end=end,
                step=step,
                available_tools=available_tools,
                history=conversation_context,
            )

            try:
                decision = self._get_agent_decision(user_prompt)

            except (ValueError, TypeError) as error:
                invalid_decisions += 1
                error_message = str(error)

                result.tool_history.append(
                    {
                        "action": "invalid_decision",
                        "error": error_message,
                    }
                )

                conversation_context.append(
                    {
                        "action": "invalid_decision",
                        "error": error_message,
                        "instruction": (
                            "Your previous response did not satisfy "
                            "the required structured decision schema. "
                            "Return a valid decision."
                        ),
                    }
                )

                if invalid_decisions >= MAX_INVALID_DECISIONS:
                    break

                continue

            invalid_decisions = 0

            if decision.action == "finish":
                result.completed = True
                break

            tool_name = decision.tool_name

            if tool_name is None:
                raise ValueError(
                    "The agent requested a tool call without a name."
                )

            call_signature = self._get_call_signature(
                tool_name,
                decision.arguments,
            )

            if call_signature in executed_calls:
                result.tool_history.append(
                    {
                        "action": "rejected",
                        "tool_name": tool_name,
                        "reason": "Duplicate tool call.",
                    }
                )

                conversation_context.append(
                    {
                        "action": "rejected",
                        "tool_name": tool_name,
                        "reason": "This exact tool call was already executed.",
                    }
                )

                continue

            executed_calls.add(call_signature)

            try:
                tool_result = self._tool_registry.execute(
                    name=tool_name,
                    arguments=decision.arguments,
                )

            except (ValueError, TypeError) as error:
                error_message = str(error)

                result.tool_history.append(
                    {
                        "action": "failed",
                        "tool_name": tool_name,
                        "error": error_message,
                    }
                )

                conversation_context.append(
                    {
                        "action": "failed",
                        "tool_name": tool_name,
                        "error": error_message,
                    }
                )

                continue

            self._collect_evidence(result, tool_result)

            result.tool_history.append(
                {
                    "action": "executed",
                    "tool_name": tool_name,
                    "content": tool_result.content,
                }
            )

            conversation_context.append(
                {
                    "action": "executed",
                    "tool_name": tool_name,
                    "content": tool_result.content,
                }
            )

        return result


    def _get_agent_decision(self, user_prompt: str) -> AgentDecision:
        """Generate and convert a structured investigation-agent decision."""

        structured_decision = self._llm_service.generate_structured(
            system_prompt=SYSTEM_PROMPT,
            user_prompt=user_prompt,
            response_model=AgentStructuredDecision,
        )

        if structured_decision.action == "finish":
            return AgentDecision(
                action="finish",
                tool_name=None,
                arguments={},
            )

        if structured_decision.tool_name == "inspect_incident_metrics":
            arguments: dict[str, object] = {
                "start": structured_decision.start,
                "end": structured_decision.end,
            }

            if structured_decision.step is not None:
                arguments["step"] = structured_decision.step

            return AgentDecision(
                action="tool_call",
                tool_name=structured_decision.tool_name,
                arguments=arguments,
            )

        if structured_decision.tool_name == "search_knowledge_base":
            arguments = {
                "query": structured_decision.query,
            }

            if structured_decision.limit is not None:
                arguments["limit"] = structured_decision.limit

            return AgentDecision(
                action="tool_call",
                tool_name=structured_decision.tool_name,
                arguments=arguments,
            )

        raise ValueError(
            f"Unsupported investigation tool: {structured_decision.tool_name}"
        )
    
    

    @staticmethod
    def _collect_evidence(
        result: InvestigationAgentResult,
        tool_result: ToolExecutionResult,
    ) -> None:
        """Preserve typed evidence returned by executed tools."""

        if tool_result.metrics is not None:
            result.metrics.extend(tool_result.metrics)

        if tool_result.knowledge_chunks is not None:
            existing_chunk_ids = {
                chunk.chunk_id
                for chunk in result.knowledge_chunks
            }

            for chunk in tool_result.knowledge_chunks:
                if chunk.chunk_id not in existing_chunk_ids:
                    result.knowledge_chunks.append(chunk)
                    existing_chunk_ids.add(chunk.chunk_id)
    

    @staticmethod
    def _get_call_signature(
        tool_name: str,
        arguments: dict[str, object],
    ) -> str:
        """Create a stable signature for duplicate-call detection."""

        return json.dumps(
            {
                "tool_name": tool_name,
                "arguments": arguments,
            },
            sort_keys=True,
        )

    @staticmethod
    def _build_user_prompt(
        incident_context: str,
        start: datetime,
        end: datetime,
        step: str,
        available_tools: list[dict[str, object]],
        history: list[dict[str, object]],
    ) -> str:
        """Build the next evidence-collection decision prompt."""

        return "\n".join(
            [
                "INVESTIGATION CONTEXT",
                incident_context,
                "",
                "HISTORICAL METRIC WINDOW",
                f"Start: {start.isoformat()}",
                f"End: {end.isoformat()}",
                f"Sampling interval: {step}",
                "",
                "AVAILABLE TOOLS",
                json.dumps(available_tools, indent=2),
                "",
                "PREVIOUS TOOL EXECUTIONS",
                json.dumps(history, indent=2),
                "",
                "DECISION INSTRUCTIONS",
                "Choose one useful approved tool call or finish.",
                "Prefer inspecting metrics and searching the knowledge "
                "base when both are relevant.",
                "Do not repeat an identical tool call.",
                "Follow the exact AgentStructuredDecision schema.",
                "Return flattened fields, not a nested arguments object.",
                "Set unused tool-specific fields to null.",
            ]
        )
