"""API v1 请求和响应模型"""

from pydantic import BaseModel, Field


class ReviewRequest(BaseModel):
    """审查请求模型"""

    text: str = Field(..., description="待审查的政策文本内容")
    model_id: str | None = Field(None, description="可选的模型 ID，不传则使用默认模型")


class ViolationItem(BaseModel):
    """批注列表项"""

    violation_id: int = Field(..., description="违规项 ID，用于标注")
    content: str = Field(..., description="被审查的具体政策措施原文或核心描述")
    measures: str = Field(..., description="指明该条款在相关法规或文件中的具体出处")
    analysis: str = Field(..., description="对该条款进行公平竞争审查的专业分析")
    attribution: str = Field(..., description="针对该风险点提出的改进建议")
    risk_level: str | None = Field(None, description="风险等级: high/medium/low")
    content_start: int | None = Field(None, description="批注内容原文开始坐标")
    content_end: int | None = Field(None, description="批注内容原文结束坐标")


class ReviewResponse(BaseModel):
    """审查响应模型"""

    is_commercial: bool = Field(..., description="是否为商业性政策")
    analysis_result: bool = Field(..., description="审查结果：True=通过，False=存在违规")
    result_detail: list[ViolationItem] = Field(..., description="违规详情列表")


class MarkRequest(BaseModel):
    """标注请求模型"""

    violation_id: int = Field(..., description="违规项 ID")
    score: int = Field(..., description="评分：-1=未确认，0-100=评分")
    annotator: str | None = Field(None, description="标注人")


class MarkResponse(BaseModel):
    """标注响应模型"""

    violation_id: int = Field(..., description="违规项 ID")
    score: int = Field(..., description="评分：-1=未确认，0-100=评分")
    mark_time: str = Field(..., description="标注时间")
    annotator: str | None = Field(None, description="标注人")
