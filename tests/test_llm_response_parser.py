
import pytest

from app.services.llm_response_parser import (
    parse_investigation_response,
)


def test_parses_valid_investigation_response() -> None:
    response_text = """
    {
        "root_cause": "Database connection pool exhaustion",
        "confidence": 0.9,
        "evidence": [
            "Active connections reached 48 out of 50"
        ],
        "recommendations": [
            "Inspect database connection pool configuration"
        ],
        "cited_chunk_ids": ["RUNBOOK-001-chunk-0"],
        "missing_information": []
    }
    """

    result = parse_investigation_response(response_text)

    assert result.root_cause == "Database connection pool exhaustion"
    assert result.confidence == 0.9
    assert len(result.evidence) == 1
    assert result.cited_chunk_ids == ["RUNBOOK-001-chunk-0"]


def test_rejects_invalid_confidence() -> None:
    response_text = """
    {
        "root_cause": "Unknown",
        "confidence": 1.5,
        "evidence": [],
        "recommendations": [],
        "cited_chunk_ids": [],
        "missing_information": []
    }
    """

    with pytest.raises(ValueError):
        parse_investigation_response(response_text)


def test_rejects_invalid_json() -> None:
    with pytest.raises(ValueError):
        parse_investigation_response("This is not JSON")
