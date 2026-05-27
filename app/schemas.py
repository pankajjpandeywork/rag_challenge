"""Pydantic request and response models for the /query endpoint."""
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

SourceType = Literal["pdf", "sql", "json_logs"]
RefusalReason = Literal["rbac_denied", "insufficient_context"]


class QueryRequest(BaseModel):
    user_id: str = Field(..., description="user id, e.g. 'alice'")
    query: str = Field(..., min_length=1)


class Citation(BaseModel):
    source: str
    snippet: str


class QueryResponse(BaseModel):
    answer: Optional[str]
    refused: bool
    refusal_reason: Optional[RefusalReason] = None
    source_type: Optional[SourceType] = None
    citations: list[Citation] = []
    confidence: float = 0.0
    retrieved_context: list[dict[str, Any]] = []
