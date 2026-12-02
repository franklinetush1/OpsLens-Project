from pydantic import BaseModel, ConfigDict, Field


class KnowledgeDocument(BaseModel):
    model_config = ConfigDict(frozen=True)

    source_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    document_type: str = Field(min_length=1)
    service: str = Field(min_length=1)
    category: str = Field(min_length=1)
    content: str = Field(min_length=1)
    file_path: str = Field(min_length=1)


class KnowledgeChunk(BaseModel):
    model_config = ConfigDict(frozen=True)

    chunk_id: str = Field(min_length=1)
    source_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    document_type: str = Field(min_length=1)
    service: str = Field(min_length=1)
    category: str = Field(min_length=1)
    content: str = Field(min_length=1)
    file_path: str = Field(min_length=1)
    chunk_index: int = Field(ge=0)

class RetrievedKnowledgeChunk(BaseModel):
    model_config = ConfigDict(frozen=True)

    chunk_id: str
    source_id: str
    title: str
    document_type: str
    service: str
    category: str
    content: str
    file_path: str
    chunk_index: int
    distance: float = Field(ge=0.0)
