"""数据库模型"""

from typing import Any

from pydantic import BaseModel, Field


class ViolationRecord(BaseModel):
    """违规项记录"""

    violation_id: int = Field(..., description="违规项 ID")
    original_content: str = Field(..., description="被审查的具体政策措施原文")
    legal_basis: str = Field(..., description="法律依据")
    analysis: str = Field(..., description="审查分析")
    modify_suggestion: str = Field(..., description="修改建议")
    risk_level: str = Field(..., description="风险等级")
    score: int = Field(-1, description="评分 (-1=未确认, 0-100=评分)")
    created_at: str = Field(..., description="创建时间")
    updated_at: str = Field(..., description="更新时间")

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ViolationRecord":
        """从字典创建实例"""
        return cls(**data)

    def to_dict(self) -> dict[str, Any]:
        """转换为字典"""
        return self.model_dump()
