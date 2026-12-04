from app.services.embedding_service import EmbeddingService
from app.services.retrieval_service import KnowledgeRetrievalService
from app.services.vector_store import VectorStore


def main() -> None:
    embedding_service = EmbeddingService()
    vector_store = VectorStore()

    retrieval_service = KnowledgeRetrievalService(
        embedding_service=embedding_service,
        vector_store=vector_store,
    )

    query = (
        "Payment requests are failing because the application "
        "cannot acquire database connections"
    )

    results = retrieval_service.retrieve(query=query, limit=3)

    for result in results:
        print(f"\nSource: {result.source_id}")
        print(f"Title: {result.title}")
        print(f"Distance: {result.distance}")
        print(f"Content:\n{result.content}")


if __name__ == "__main__":
    main()