from pathlib import Path

import pytest

from app.services.document_loader import load_knowledge_documents


def test_loads_knowledge_documents() -> None:
    knowledge_base_dir = Path("knowledge_base")

    documents = load_knowledge_documents(knowledge_base_dir)

    assert len(documents) == 4

    source_ids = {document.source_id for document in documents}

    assert source_ids == {
        "RUNBOOK-001",
        "RUNBOOK-002",
        "RUNBOOK-003",
        "HIST-001",
    }


def test_raises_error_for_missing_directory(tmp_path: Path) -> None:
    missing_directory = tmp_path / "missing"

    with pytest.raises(FileNotFoundError):
        load_knowledge_documents(missing_directory)


def test_returns_empty_list_for_empty_directory(tmp_path: Path) -> None:
    documents = load_knowledge_documents(tmp_path)

    assert documents == []


def test_raises_error_when_required_metadata_is_missing(
    tmp_path: Path,
) -> None:
    document_path = tmp_path / "incomplete.md"
    document_path.write_text(
        "# Incomplete Runbook\n\n"
        "Document Type: Runbook\n"
        "Service: Payments\n"
        "Category: Database\n\n"
        "## Overview\n\n"
        "An example runbook.",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="source_id"):
        load_knowledge_documents(tmp_path)