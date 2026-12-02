
import logging
from functools import lru_cache
from pathlib import Path
from uuid import UUID

from dotenv import load_dotenv
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models.incident import Incident
from app.repositories.incident_repository import IncidentRepository
from app.schemas.incident import (
    InvestigationResult,
    InvestigationSource,
)
from app.services.embedding_service import EmbeddingService
from app.services.llm_investigation_service import investigate_with_llm
from app.services.llm_service import LLMService
from app.services.retrieval_service import KnowledgeRetrievalService
from app.services.vector_store import VectorStore


logger = logging.getLogger(__name__)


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
    """Investigate an incident using retrieved knowledge and an LLM."""

    retrieval_service = get_retrieval_service()
    llm_service = get_llm_service()

    query = "\n".join(
        [
            incident.title,
            incident.description,
            *incident.logs,
        ]
    )

    retrieved_chunks = retrieval_service.retrieve(
        query=query,
        limit=3,
    )

    llm_result = investigate_with_llm(
        incident=incident,
        retrieved_chunks=retrieved_chunks,
        llm_service=llm_service,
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
        for chunk in retrieved_chunks
        if chunk.chunk_id in cited_chunk_ids
    ]

    return InvestigationResult(
        root_cause=llm_result.root_cause,
        confidence=llm_result.confidence,
        evidence=llm_result.evidence,
        recommendations=llm_result.recommendations,
        method="llm_rag",
        sources=sources,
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
