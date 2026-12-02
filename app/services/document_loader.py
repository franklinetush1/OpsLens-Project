from pathlib import Path

from app.schemas.knowledge import KnowledgeDocument


def _extract_metadata(lines: list[str]) -> dict[str, str]:
    metadata: dict[str, str] = {}

    for line in lines:
        if line.startswith("## "):
            break

        if ":" not in line or line.startswith("#"):
            continue

        key, value = line.split(":", maxsplit=1)
        normalized_key = key.strip().casefold().replace(" ", "_")
        metadata[normalized_key] = value.strip()

    return metadata


def _extract_title(lines: list[str]) -> str:
    for line in lines:
        if line.startswith("# "):
            return line.removeprefix("# ").strip()

    raise ValueError("Knowledge document is missing a title")


def _get_required_metadata(
    metadata: dict[str, str],
    key: str,
    file_path: Path,
) -> str:
    value = metadata.get(key)

    if value is None or not value:
        raise ValueError(
            f"Missing required metadata '{key}' in {file_path}"
        )

    return value


def load_knowledge_documents(
    knowledge_base_dir: Path,
) -> list[KnowledgeDocument]:
    if not knowledge_base_dir.exists():
        raise FileNotFoundError(
            f"Knowledge base directory not found: {knowledge_base_dir}"
        )

    documents: list[KnowledgeDocument] = []

    for file_path in sorted(knowledge_base_dir.rglob("*.md")):
        text = file_path.read_text(encoding="utf-8")
        lines = text.splitlines()

        if not text.strip():
            raise ValueError(f"Knowledge document is empty: {file_path}")

        metadata = _extract_metadata(lines)

        document = KnowledgeDocument(
            source_id=_get_required_metadata(metadata, "source_id", file_path),
            title=_extract_title(lines),
            document_type=_get_required_metadata(
                metadata, "document_type", file_path
            ),
            service=_get_required_metadata(metadata, "service", file_path),
            category=_get_required_metadata(metadata, "category", file_path),
            content=text,
            file_path=str(file_path),
        )

        documents.append(document)

    return documents