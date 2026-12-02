from app.services.embedding_service import EmbeddingService


def main() -> None:
    embedding_service = EmbeddingService()

    sample_texts = [
        "Unable to acquire a database connection.",
        "The database connection pool has exhausted its available connections.",
        "The authentication token has expired.",
    ]

    embeddings = embedding_service.embed_documents(sample_texts)

    print(f"Number of embeddings: {len(embeddings)}")

    for index, embedding in enumerate(embeddings):
        print(
            f"Embedding {index + 1}: "
            f"{len(embedding)} dimensions"
        )

    query_embedding = embedding_service.embed_query(
        "Database connection pool exhaustion"
    )

    print(f"Query embedding dimensions: {len(query_embedding)}")


if __name__ == "__main__":
    main()