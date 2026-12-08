
import logging
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from uuid import UUID

from dotenv import load_dotenv
from sqlalchemy.orm import Session

from app.agents.investigation_agent import InvestigationAgent
from app.database import SessionLocal
from app.models.incident import Incident
from app.repositories.incident_repository import IncidentRepository
from app.schemas.incident import (
    InvestigationResult,
    InvestigationSource,
)
from app.services.embedding_service import EmbeddingService
from app.services.llm_investigation_service import (
    build_evidence_catalogue,
    investigate_with_llm,
)
from app.services.llm_service import LLMService
from app.services.metrics_investigation_service import (
    MetricsInvestigationService,
)
from app.services.retrieval_service import KnowledgeRetrievalService
from app.services.vector_store import VectorStore
from app.tools.investigation_tools import InvestigationTools
from app.tools.tool_registry import InvestigationToolRegistry


logger = logging.getLogger(__name__)

METRIC_WINDOW_MINUTES = 15
METRIC_SAMPLING_INTERVAL = "2m"


@lru_cache(maxsize=1)
def get_retrieval_service() -> KnowledgeRetrievalService:
    """Create and reuse the knowledge retrieval dependencies."""

    project_root = Path(__file__).resolve().parents[2]

    return KnowledgeRetrievalService(
        embedding_service=EmbeddingService(),
        vector_store=VectorStore(
            storage_path=project_root / "chroma_data"
        ),
    )


@lru_cache(maxsize=1)
def get_llm_service() -> LLMService:
    """Create and reuse the configured LLM client."""

    load_dotenv()
    return LLMService.from_environment()


def _get_incident_time(
    incident: Incident,
) -> tuple[datetime, str]:
    """Return the incident timestamp and its source."""

    if incident.occurred_at is not None:
        incident_time = incident.occurred_at
        timestamp_source = "occurred_at"
    elif incident.created_at is not None:
        incident_time = incident.created_at
        timestamp_source = "created_at (estimated occurrence time)"
    else:
        raise ValueError(
            "Incident has neither an occurrence timestamp "
            "nor a creation timestamp."
        )

    if incident_time.tzinfo is None or incident_time.utcoffset() is None:
        incident_time = incident_time.replace(tzinfo=timezone.utc)

    return incident_time, timestamp_source


def analyze_incident(incident: Incident) -> InvestigationResult:
    """Analyse incident logs using predefined failure patterns."""

    searchable_text = " ".join(
        [incident.description, *incident.logs]
    ).casefold()

    hikari_keywords = (
        "hikari",
        "active connections",
        "connection pool",
        "unable to acquire database connection",
        "connection unavailable",
    )

    if any(keyword in searchable_text for keyword in hikari_keywords):
        evidence = [
            log
            for log in incident.logs
            if any(
                keyword in log.casefold()
                for keyword in hikari_keywords
            )
        ]

        return InvestigationResult(
            root_cause="Database connection pool exhaustion",
            confidence=0.85,
            evidence=evidence,
            recommendations=[
                "Inspect database connection pool configuration.",
                "Check whether connections are being released correctly.",
                "Review database query duration and connection usage.",
                "Check database capacity and connection limits.",
            ],
            method="rule_based_baseline",
        )

    return InvestigationResult(
        root_cause="Insufficient evidence to identify a root cause",
        confidence=0.2,
        evidence=[],
        recommendations=[
            "Collect additional application logs around the incident.",
            "Inspect service metrics such as error rate and response latency.",
            "Check recent deployments and configuration changes.",
        ],
        method="rule_based_baseline",
    )


def analyze_incident_with_ai(
    incident: Incident,
) -> InvestigationResult:
    """Investigate an incident using an agent, RAG and an LLM."""

    retrieval_service = get_retrieval_service()
    llm_service = get_llm_service()
    metrics_service = MetricsInvestigationService()

    incident_time, timestamp_source = _get_incident_time(incident)

    window_start = incident_time - timedelta(
        minutes=METRIC_WINDOW_MINUTES
    )
    window_end = incident_time + timedelta(
        minutes=METRIC_WINDOW_MINUTES
    )

    incident_context = "\n".join(
        [
            f"Incident title: {incident.title}",
            f"Description: {incident.description}",
            f"Service: {incident.service_name}",
            f"Severity: {incident.severity}",
            "Logs:",
            *incident.logs,
        ]
    )

    incident_time_context = (
        f"Incident timestamp: {incident_time.isoformat()}. "
        f"Timestamp source: {timestamp_source}. "
        f"Historical metric window: {window_start.isoformat()} "
        f"to {window_end.isoformat()}. "
        f"Sampling interval: {METRIC_SAMPLING_INTERVAL}. "
        "Metric observations are historical samples. "
        "Consider their timestamps when evaluating whether "
        "a metric change occurred before, during or after "
        "the incident."
    )

    investigation_tools = InvestigationTools(
        metrics_service=metrics_service,
        retrieval_service=retrieval_service,
    )

    tool_registry = InvestigationToolRegistry(
        tools=investigation_tools,
    )

    agent = InvestigationAgent(
        llm_service=llm_service,
        tool_registry=tool_registry,
    )

    agent_result = agent.investigate(
        incident_context=incident_context,
        start=window_start,
        end=window_end,
        step=METRIC_SAMPLING_INTERVAL,
    )

    llm_result = investigate_with_llm(
        incident=incident,
        retrieved_chunks=agent_result.knowledge_chunks,
        llm_service=llm_service,
        metrics=agent_result.metrics,
        incident_time_context=incident_time_context,
    )

    evidence_catalogue = build_evidence_catalogue(
    incident=incident,
    retrieved_chunks=agent_result.knowledge_chunks,
    metrics=agent_result.metrics,
    )

    cited_chunk_ids = set(llm_result.cited_chunk_ids)

    sources = [
        InvestigationSource(
            source_id=chunk.source_id,
            title=chunk.title,
            document_type=chunk.document_type,
            file_path=chunk.file_path,
            chunk_id=chunk.chunk_id,
            distance=chunk.distance,
        )
        for chunk in agent_result.knowledge_chunks
        if chunk.chunk_id in cited_chunk_ids
    ]

    return InvestigationResult(
        root_cause=llm_result.root_cause,
        confidence=llm_result.confidence,
        evidence=llm_result.evidence,
        observations=[
            observation.model_dump()
            for observation in llm_result.observations
        ],
        analysis=llm_result.analysis,
        hypotheses=[
            hypothesis.model_dump()
            for hypothesis in llm_result.hypotheses
        ],
        recommendations=llm_result.recommendations,
        method="llm_agent_rag",
        sources=sources,
        evidence_catalogue=evidence_catalogue,
        missing_information=llm_result.missing_information,
    )


def investigate_incident(
    incident_id: UUID,
    user_id: UUID,
) -> None:
    """Run an investigation in an independent database session."""

    db: Session = SessionLocal()

    try:
        incident = IncidentRepository.get_by_id(
            db,
            incident_id,
            user_id,
        )

        if incident is None:
            logger.warning(
                "Incident %s was not found for investigation",
                incident_id,
            )
            return

        IncidentRepository.update_investigation(
            db,
            incident_id,
            user_id,
            "investigating",
            None,
        )

        try:
            result = analyze_incident_with_ai(incident)

        except Exception:
            logger.exception(
                "AI investigation failed for incident %s. "
                "Using the rule-based baseline.",
                incident_id,
            )

            result = analyze_incident(incident)

        IncidentRepository.update_investigation(
            db,
            incident_id,
            user_id,
            "completed",
            result.model_dump(mode="json"),
        )

    except Exception:
        db.rollback()

        logger.exception(
            "Investigation failed for incident %s",
            incident_id,
        )

        try:
            IncidentRepository.update_investigation(
                db,
                incident_id,
                user_id,
                "failed",
                None,
            )
        except Exception:
            db.rollback()
            logger.exception(
                "Could not update failed status for incident %s",
                incident_id,
            )

    finally:
        db.close()
