"""审查工作流数据模型"""

from pydantic import BaseModel, ConfigDict, Field


class Violation(BaseModel):
    """违规项模型"""

    violation_id: int | None = Field(None, description="违规项 ID")
    CoD: str | None = Field(None, description="条款代码")
    original_content: str = Field(..., description="被审查的具体政策措施原文")
    legal_basis: str = Field(..., description="法律依据")
    analysis: str = Field(..., description="对该条款进行公平竞争审查的专业分析")
    modify_suggestion: str = Field(..., description="针对该风险点提出的改进建议")
    risk_level: str = Field(..., description="风险等级 (高/中/低)")


class CheckResult(BaseModel):
    """审查结果模型"""

    document_id: str = Field(..., description="文档 ID")
    summary: str = Field(..., description="审查摘要")
    total_violations: int = Field(..., description="违规项总数")
    violations: list[Violation] = Field(..., description="违规项列表")


class Embedding(BaseModel):
    """Embedding 数据模型"""

    model_config = ConfigDict(populate_by_name=True)

    document: str = Field(..., description="文档文本内容", alias="document")
    embedding: list[float] = Field(..., description="向量表示", alias="embedding")
    metadata: dict[str, str] = Field(..., description="元数据", alias="metadata")
