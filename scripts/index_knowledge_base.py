from pathlib import Path

from app.services.document_chunker import chunk_documents
from app.services.document_loader import load_knowledge_documents
from app.services.embedding_service import EmbeddingService
from app.services.vector_store import VectorStore


def main() -> None:
    knowledge_base_dir = Path("knowledge_base")

    documents = load_knowledge_documents(knowledge_base_dir)
    chunks = chunk_documents(documents)

    embedding_service = EmbeddingService()

    embeddings = embedding_service.embed_documents(
        [chunk.content for chunk in chunks]
    )

    vector_store = VectorStore()
    vector_store.add_chunks(chunks, embeddings)

    print(f"Documents loaded: {len(documents)}")
    print(f"Chunks generated: {len(chunks)}")
    print(f"Chunks stored: {vector_store.count()}")

    query = (
        "The payment service cannot acquire database connections "
        "and requests are timing out."
    )

    query_embedding = embedding_service.embed_query(query)
    results = vector_store.search(query_embedding, limit=3)

    print("\nRetrieved knowledge:")

    for result in results:
        print(f"\nSource: {result.source_id}")
        print(f"Title: {result.title}")
        print(f"Distance: {result.distance:.4f}")
        print(f"Content: {result.content[:250]}")


if __name__ == "__main__":
    main()