from pathlib import Path

import chromadb
from chromadb.api.models.Collection import Collection

from app.schemas.knowledge import KnowledgeChunk, RetrievedKnowledgeChunk


COLLECTION_NAME = "opslens_knowledge"


def _get_string_metadata(
    metadata: dict[str, str | int | float | bool],
    key: str,
) -> str:
    value = metadata.get(key)

    if not isinstance(value, str):
        raise ValueError(f"Missing or invalid metadata field: {key}")

    return value


def _get_integer_metadata(
    metadata: dict[str, str | int | float | bool],
    key: str,
) -> int:
    value = metadata.get(key)

    if not isinstance(value, int):
        raise ValueError(f"Missing or invalid metadata field: {key}")

    return value


class VectorStore:
    def __init__(
        self,
        storage_path: Path = Path("chroma_data"),
    ) -> None:
        self._client = chromadb.PersistentClient(
            path=str(storage_path),
        )

        self._collection: Collection = (
            self._client.get_or_create_collection(
                name=COLLECTION_NAME,
                configuration={"hnsw": {"space": "cosine"}},
            )
        )

    def add_chunks(
        self,
        chunks: list[KnowledgeChunk],
        embeddings: list[list[float]],
    ) -> None:
        if len(chunks) != len(embeddings):
            raise ValueError(
                "The number of chunks must match the number of embeddings"
            )

        if not chunks:
            return

        for embedding in embeddings:
            if len(embedding) != 384:
                raise ValueError(
                    "Each embedding must contain 384 dimensions"
                )

        self._collection.upsert(
            ids=[chunk.chunk_id for chunk in chunks],
            embeddings=embeddings,
            documents=[chunk.content for chunk in chunks],
            metadatas=[
                {
                    "source_id": chunk.source_id,
                    "title": chunk.title,
                    "document_type": chunk.document_type,
                    "service": chunk.service,
                    "category": chunk.category,
                    "file_path": chunk.file_path,
                    "chunk_index": chunk.chunk_index,
                }
                for chunk in chunks
            ],
        )

    def search(
        self,
        query_embedding: list[float],
        limit: int = 3,
    ) -> list[RetrievedKnowledgeChunk]:
        if len(query_embedding) != 384:
            raise ValueError(
                "The query embedding must contain 384 dimensions"
            )

        if limit <= 0:
            raise ValueError("limit must be greater than zero")

        if self._collection.count() == 0:
            return []

        result = self._collection.query(
            query_embeddings=[query_embedding],
            n_results=limit,
            include=["documents", "metadatas", "distances"],
        )

        documents = result["documents"]
        metadatas = result["metadatas"]
        distances = result["distances"]
        identifiers = result["ids"]

        if (
            not documents
            or not metadatas
            or not distances
            or not identifiers
        ):
            return []

        query_documents = documents[0]
        query_metadatas = metadatas[0]
        query_distances = distances[0]
        query_identifiers = identifiers[0]

        retrieved_chunks: list[RetrievedKnowledgeChunk] = []

        for index, metadata in enumerate(query_metadatas):
            document = query_documents[index]
            distance = query_distances[index]

            if metadata is None or document is None or distance is None:
                continue

            retrieved_chunks.append(
                RetrievedKnowledgeChunk(
                    chunk_id=query_identifiers[index],
                    source_id=_get_string_metadata(metadata, "source_id"),
                    title=_get_string_metadata(metadata, "title"),
                    document_type=_get_string_metadata(
                        metadata, "document_type"
                    ),
                    service=_get_string_metadata(metadata, "service"),
                    category=_get_string_metadata(metadata, "category"),
                    content=document,
                    file_path=_get_string_metadata(metadata, "file_path"),
                    chunk_index=_get_integer_metadata(
                        metadata, "chunk_index"
                    ),
                    distance=distance,
                )
            )

        return retrieved_chunks

    def count(self) -> int:
        return self._collection.count()