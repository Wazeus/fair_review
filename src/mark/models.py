"""标注模块数据模型。"""

from pydantic import BaseModel, Field


class MarkRequest(BaseModel):
    """标注请求模型。"""

    violation_id: int = Field(..., description="违规项 ID")
    original_content: str = Field(..., description="被审查的具体政策措施原文")
    legal_basis: str = Field(..., description="法律依据")
    analysis: str = Field(..., description="审查分析")
    modify_suggestion: str = Field(..., description="修改建议")
    risk_level: str = Field(..., description="风险等级")


class MarkResult(BaseModel):
    """标注结果模型。"""

    violation_id: int = Field(..., description="违规项 ID")
    score: int = Field(..., description="评分 (-1=未确认, 0-100=评分)")
    mark_time: str = Field(..., description="标注时间（2025-11-14T15:30:00Z）")
    annotator: str | None = Field(None, description="标注人")
    comment: str | None = Field(None, description="标注备注")
