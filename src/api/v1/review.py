"""审查相关 API 端点"""

from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse
from loguru import logger

from ...core.checker_flexible import get_default_model_id, get_model_config
from ...core.workflow import run_check_workflow_async
from .models import ReviewRequest, ReviewResponse, ViolationItem

router = APIRouter(prefix="/api/v1", tags=["review"])


def map_risk_level(risk_level: str) -> str:
    """将风险等级映射为 API 格式"""
    mapping = {"高风险": "high", "高": "high", "中风险": "medium", "中": "medium", "低风险": "low", "低": "low"}
    return mapping.get(risk_level, "medium")


def find_text_position(full_text: str, target_text: str) -> tuple[int | None, int | None]:
    """在完整文本中查找目标文本的位置"""
    normalized_full = full_text.replace(" ", "").replace("\n", "").replace("\r", "")
    normalized_target = target_text.replace(" ", "").replace("\n", "").replace("\r", "")

    start_pos = normalized_full.find(normalized_target)
    if start_pos == -1:
        return None, None

    end_pos = start_pos + len(normalized_target)
    return start_pos, end_pos


@router.post("/review", response_model=ReviewResponse)
async def review_text(request: ReviewRequest) -> JSONResponse:
    """审查政策文本"""
    try:
        logger.info("收到审查请求，文本长度: {} 字符", len(request.text))
        logger.info("请求文本内容: {}", request.text[:200] + "..." if len(request.text) > 200 else request.text)

        model_id = request.model_id or get_default_model_id()
        model_config = get_model_config(model_id)
        logger.info("使用模型: {}", model_id)

        # LLM 结果自动存入数据库（在 workflow 中处理）
        check_result, elapsed_time, _ = await run_check_workflow_async(
            document_id="api_request", model_config=model_config, text_content=request.text, save_to_db=True
        )

        logger.info("审查完成，耗时: {:.2f} 秒", elapsed_time)

        if check_result is None or check_result.total_violations == 0:
            return JSONResponse(
                content={"iscommercial": True, "analysisresult": True, "resultdetail": []}, status_code=200
            )

        result_detail: list[dict[str, Any]] = []
        for violation in check_result.violations:
            start_pos, end_pos = find_text_position(request.text, violation.original_content)
            item = ViolationItem(
                violation_id=violation.violation_id or "",
                content=violation.original_content,
                measures=violation.legal_basis,
                analysis=violation.analysis,
                attribution=violation.modify_suggestion,
                risk_level=map_risk_level(violation.risk_level),
                content_start=start_pos,
                content_end=end_pos,
            )
            result_detail.append(item.model_dump())

        response = ReviewResponse(
            is_commercial=True,
            analysis_result=False,
            result_detail=result_detail,
        )
        return JSONResponse(content=response.model_dump(), status_code=200)

    except Exception as e:
        logger.error("审查过程出错: {}", e)
        raise HTTPException(status_code=500, detail=f"审查失败: {str(e)}") from e
