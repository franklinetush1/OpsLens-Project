
from app.schemas.knowledge import RetrievedKnowledgeChunk
from app.services.embedding_service import EmbeddingService
from app.services.vector_store import VectorStore


class KnowledgeRetrievalService:
    def __init__(
        self,
        embedding_service: EmbeddingService,
        vector_store: VectorStore,
    ) -> None:
        self._embedding_service = embedding_service
        self._vector_store = vector_store

    def retrieve(
        self,
        query: str,
        limit: int = 3,
    ) -> list[RetrievedKnowledgeChunk]:
        normalized_query = query.strip()

        if not normalized_query:
            raise ValueError("Search query cannot be empty")

        if limit <= 0:
            raise ValueError("Limit must be greater than zero")

        query_embedding = self._embedding_service.embed_query(
            normalized_query
        )

        return self._vector_store.search(
            query_embedding=query_embedding,
            limit=limit,
        )
