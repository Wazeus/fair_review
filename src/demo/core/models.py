"""Data models for Demo workflow."""

from pydantic import BaseModel, ConfigDict, Field


class ViolationDetails(BaseModel):
    original_content: str
    violation_type: str
    legal_basis: str | dict[str, str]
    analysis: str


class Violation(BaseModel):
    matched_source: str
    violation_details: ViolationDetails
    suggestion: str
    risk_level: str


class CheckResult(BaseModel):
    document_id: str
    summary: str
    total_violations: int
    violations: list[Violation]


class Embedding(BaseModel):
    """embedding 数据模型"""

    model_config = ConfigDict(populate_by_name=True)

    document: str = Field(alias="document")
    embedding: list[float] = Field(alias="embedding")
    metadata: dict[str, str] = Field(alias="metadata")
