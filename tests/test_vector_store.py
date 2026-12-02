from pathlib import Path

import pytest

from app.schemas.knowledge import KnowledgeChunk
from app.services.vector_store import VectorStore


@pytest.fixture
def sample_chunk() -> KnowledgeChunk:
    return KnowledgeChunk(
        chunk_id="RUNBOOK-001::chunk-0",
        source_id="RUNBOOK-001",
        title="Database Connection Pool Exhaustion",
        document_type="Runbook",
        service="Backend Applications",
        category="Database",
        content="The application cannot acquire a database connection.",
        file_path="knowledge_base/runbooks/database_connection_pool.md",
        chunk_index=0,
    )


def test_stores_and_retrieves_chunks(
    tmp_path: Path,
    sample_chunk: KnowledgeChunk,
) -> None:
    vector_store = VectorStore(tmp_path / "chroma")
    embedding = [1.0] + [0.0] * 383

    vector_store.add_chunks([sample_chunk], [embedding])

    results = vector_store.search(embedding)

    assert vector_store.count() == 1
    assert len(results) == 1
    assert results[0].source_id == "RUNBOOK-001"
    assert results[0].title == sample_chunk.title
    assert results[0].chunk_id == sample_chunk.chunk_id


def test_upsert_does_not_create_duplicates(
    tmp_path: Path,
    sample_chunk: KnowledgeChunk,
) -> None:
    vector_store = VectorStore(tmp_path / "chroma")
    embedding = [1.0] + [0.0] * 383

    vector_store.add_chunks([sample_chunk], [embedding])
    vector_store.add_chunks([sample_chunk], [embedding])

    assert vector_store.count() == 1


def test_returns_empty_list_for_empty_collection(
    tmp_path: Path,
) -> None:
    vector_store = VectorStore(tmp_path / "chroma")
    embedding = [1.0] + [0.0] * 383

    results = vector_store.search(embedding)

    assert results == []


def test_rejects_mismatched_chunk_and_embedding_counts(
    tmp_path: Path,
    sample_chunk: KnowledgeChunk,
) -> None:
    vector_store = VectorStore(tmp_path / "chroma")

    with pytest.raises(ValueError, match="number of chunks"):
        vector_store.add_chunks(
            [sample_chunk],
            [],
        )


def test_rejects_invalid_embedding_dimensions(
    tmp_path: Path,
    sample_chunk: KnowledgeChunk,
) -> None:
    vector_store = VectorStore(tmp_path / "chroma")

    with pytest.raises(ValueError, match="384 dimensions"):
        vector_store.add_chunks(
            [sample_chunk],
            [[1.0, 0.0]],
        )