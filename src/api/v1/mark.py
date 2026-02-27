"""标注相关 API 端点"""

from fastapi import APIRouter, HTTPException
from loguru import logger

from ...mark.marker import Marker
from .models import MarkRequest, MarkResponse

router = APIRouter(prefix="/api/v1", tags=["mark"])


@router.post("/mark", response_model=MarkResponse)
async def mark_violation(request: MarkRequest) -> MarkResponse:
    """对 LLM 审查结果进行标注"""
    if request.score != -1 and not (0 <= request.score <= 100):
        raise HTTPException(status_code=422, detail=f"无效的评分: {request.score}，有效值: -1（未确认）或 0-100")

    marker = Marker(annotator=request.annotator)
    result = marker.mark_by_id(
        violation_id=request.violation_id,
        score=request.score,
    )

    if result is None:
        raise HTTPException(status_code=404, detail=f"未找到违规项: {request.violation_id}")

    logger.info("标注完成: {} -> {}", request.violation_id, request.score)

    return MarkResponse(
        violation_id=result.violation_id,
        score=result.score,
        mark_time=result.mark_time,
        annotator=result.annotator,
    )
