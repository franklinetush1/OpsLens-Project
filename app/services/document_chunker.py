from app.schemas.knowledge import KnowledgeChunk, KnowledgeDocument


def _split_document_text(
    text: str,
    chunk_size: int,
    overlap: int,
) -> list[str]:
    chunks: list[str] = []
    start = 0
    text_length = len(text)

    while start < text_length:
        end = min(start + chunk_size, text_length)

        if end < text_length:
            paragraph_boundary = text.rfind("\n\n", start, end)

            if paragraph_boundary > start + chunk_size // 2:
                end = paragraph_boundary
            else:
                word_boundary = text.rfind(" ", start, end)

                if word_boundary > start:
                    end = word_boundary

        chunk_content = text[start:end].strip()

        if chunk_content:
            chunks.append(chunk_content)

        if end >= text_length:
            break

        start = max(end - overlap, start + 1)

    return chunks


def chunk_document(
    document: KnowledgeDocument,
    chunk_size: int = 800,
    overlap: int = 100,
) -> list[KnowledgeChunk]:
    if chunk_size <= 0:
        raise ValueError("chunk_size must be greater than zero")

    if overlap < 0 or overlap >= chunk_size:
        raise ValueError(
            "overlap must be non-negative and smaller than chunk_size"
        )

    text_chunks = _split_document_text(
        document.content,
        chunk_size,
        overlap,
    )

    return [
        KnowledgeChunk(
            chunk_id=f"{document.source_id}::chunk-{index}",
            source_id=document.source_id,
            title=document.title,
            document_type=document.document_type,
            service=document.service,
            category=document.category,
            content=content,
            file_path=document.file_path,
            chunk_index=index,
        )
        for index, content in enumerate(text_chunks)
    ]


def chunk_documents(
    documents: list[KnowledgeDocument],
    chunk_size: int = 800,
    overlap: int = 100,
) -> list[KnowledgeChunk]:
    chunks: list[KnowledgeChunk] = []

    for document in documents:
        chunks.extend(
            chunk_document(document, chunk_size, overlap)
        )

    return chunks