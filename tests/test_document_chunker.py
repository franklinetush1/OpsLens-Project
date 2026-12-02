import pytest

from app.schemas.knowledge import KnowledgeDocument
from app.services.document_chunker import (
    chunk_document,
    chunk_documents,
)


@pytest.fixture
def sample_document() -> KnowledgeDocument:
    return KnowledgeDocument(
        source_id="RUNBOOK-001",
        title="Database Connection Pool Exhaustion",
        document_type="Runbook",
        service="Backend Applications",
        category="Database",
        content="A" * 2000,
        file_path="knowledge_base/runbooks/database_connection_pool.md",
    )


def test_chunks_document(sample_document: KnowledgeDocument) -> None:
    chunks = chunk_document(sample_document, chunk_size=800, overlap=100)

    assert len(chunks) > 1
    assert chunks[0].source_id == "RUNBOOK-001"
    assert chunks[0].chunk_index == 0
    assert chunks[0].chunk_id == "RUNBOOK-001::chunk-0"


def test_chunks_preserve_document_metadata(
    sample_document: KnowledgeDocument,
) -> None:
    chunks = chunk_document(sample_document)

    for chunk in chunks:
        assert chunk.title == sample_document.title
        assert chunk.category == sample_document.category
        assert chunk.file_path == sample_document.file_path


def test_chunks_multiple_documents(
    sample_document: KnowledgeDocument,
) -> None:
    second_document = sample_document.model_copy(
        update={"source_id": "HIST-001"}
    )

    chunks = chunk_documents([sample_document, second_document])

    source_ids = {chunk.source_id for chunk in chunks}

    assert source_ids == {"RUNBOOK-001", "HIST-001"}


def test_rejects_invalid_chunk_size(
    sample_document: KnowledgeDocument,
) -> None:
    with pytest.raises(ValueError):
        chunk_document(sample_document, chunk_size=0)


def test_rejects_invalid_overlap(
    sample_document: KnowledgeDocument,
) -> None:
    with pytest.raises(ValueError):
        chunk_document(sample_document, chunk_size=100, overlap=100)