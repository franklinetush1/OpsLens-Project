
from app.schemas.knowledge import RetrievedKnowledgeChunk
from app.services.retrieval_service import KnowledgeRetrievalService


class FakeEmbeddingService:
    def embed_query(self, text: str) -> list[float]:
        return [1.0] * 384


class FakeVectorStore:
    def search(
        self,
        query_embedding: list[float],
        limit: int = 3,
    ) -> list[RetrievedKnowledgeChunk]:
        return [
            RetrievedKnowledgeChunk(
                chunk_id="chunk-001",
                source_id="RUNBOOK-001",
                title="Database Connection Pool",
                document_type="runbook",
                service="payment-service",
                category="database",
                content="Check active database connections.",
                file_path="knowledge_base/runbooks/database_connection_pool.md",
                chunk_index=0,
                distance=0.15,
            )
        ][:limit]


def test_retrieves_relevant_knowledge() -> None:
    retrieval_service = KnowledgeRetrievalService(
        embedding_service=FakeEmbeddingService(),
        vector_store=FakeVectorStore(),
    )

    results = retrieval_service.retrieve(
        "Payment service cannot acquire database connections"
    )

    assert len(results) == 1
    assert results[0].source_id == "RUNBOOK-001"
    assert results[0].chunk_id == "chunk-001"


def test_rejects_empty_query() -> None:
    retrieval_service = KnowledgeRetrievalService(
        embedding_service=FakeEmbeddingService(),
        vector_store=FakeVectorStore(),
    )

    try:
        retrieval_service.retrieve("   ")
    except ValueError as error:
        assert str(error) == "Search query cannot be empty"
    else:
        raise AssertionError("Expected ValueError for an empty query")
