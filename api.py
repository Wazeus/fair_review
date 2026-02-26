"""
FastAPI 接口模块
提供文本审查的 HTTP API 接口
"""

import asyncio
import os
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from loguru import logger
from pydantic import BaseModel, Field

from src.demo.core.checker_flexible import get_default_model_id, get_model_config
from src.demo.core.workflow import run_check_workflow_async
from src.demo.utils.paths import (
    PROJECT_ROOT,
    CHUNK_MODEL_PATH,
    PROMPTS_DIR,
    BASE_DATA_DIR,
    CHROMA_DB_DIR,
    EMBEDDING_DATA_DIR,
    LOGS_DIR,
    DEFAULT_DOCS_DIR,
    OUTPUT_DIR,
    LLM_OUTPUTS_DIR,
    TEST_DOCS_DIR,
    get_absolute_path,
    ensure_directory_exists
)


# ========== 请求/响应模型 ==========
class ReviewRequest(BaseModel):
    """审查请求模型"""

    text: str = Field(..., description="待审查的政策文本内容")
    model_id: str | None = Field(None, description="可选的模型 ID，不传则使用默认模型")


class ViolationItem(BaseModel):
    """批注列表项"""

    content: str = Field(..., description="被审查的具体政策措施原文或核心描述")
    measures: str = Field(..., description="指明该条款在相关法规或文件中的具体出处")
    analysis: str = Field(..., description="对该条款进行公平竞争审查的专业分析")
    attribution: str = Field(..., description="针对该风险点提出的改进建议")
    risklevel: str | None = Field(None, description="风险等级: high/medium/low")
    contentStart: int | None = Field(None, description="批注内容原文开始坐标")
    contentEnd: int | None = Field(None, description="批注内容原文结束坐标")


class ReviewResponse(BaseModel):
    """审查响应模型"""

    iscommercial: bool = Field(..., description="是否为商业性政策")
    analysisresult: bool = Field(..., description="审查结果：True=通过，False=存在违规")
    resultdetail: list[ViolationItem] = Field(..., description="违规详情列表")


# ========== FastAPI 应用 ==========
app = FastAPI(
    title="公平竞争审查 API",
    description="提供政策文本的公平竞争审查服务",
    version="0.5.0",
)


def map_risk_level(risk_level: str) -> str:
    """将风险等级映射为 API 格式"""
    mapping = {"高风险": "high", "高": "high", "中风险": "medium", "中": "medium", "低风险": "low", "低": "low"}
    return mapping.get(risk_level, "medium")


def find_text_position(full_text: str, target_text: str) -> tuple[int | None, int | None]:
    """
    在完整文本中查找目标文本的位置

    Args:
        full_text: 完整文本
        target_text: 要查找的目标文本

    Returns:
        (start_pos, end_pos) 元组，如果未找到则返回 (None, None)
    """
    # 移除空格和换行符进行匹配
    normalized_full = full_text.replace(" ", "").replace("\n", "").replace("\r", "")
    normalized_target = target_text.replace(" ", "").replace("\n", "").replace("\r", "")

    start_pos = normalized_full.find(normalized_target)
    if start_pos == -1:
        return None, None

    end_pos = start_pos + len(normalized_target)
    return start_pos, end_pos


@app.post("/api/review", response_model=ReviewResponse)
async def review_text(request: ReviewRequest) -> JSONResponse:
    """
    审查政策文本

    Args:
        request: 包含待审查文本的请求

    Returns:
        审查结果，包含违规详情列表
    """
    try:
        logger.info("收到审查请求，文本长度: {} 字符", len(request.text))
        logger.info("请求文本内容: {}", request.text[:200] + "..." if len(request.text) > 200 else request.text)

        # 获取模型配置
        model_id = request.model_id or get_default_model_id()
        model_config = get_model_config(model_id)
        logger.info("使用模型: {}", model_id)

        # 执行审查工作流（直接传入文本内容，无需临时文件）
        check_result, elapsed_time, _ = await run_check_workflow_async(
            document_id="api_request", 
            model_config=model_config,
            text_content=request.text
        )

        logger.info("审查完成，耗时: {:.2f} 秒", elapsed_time)

        # 构建响应
        if check_result is None or check_result.total_violations == 0:
            # 未发现违规
            return JSONResponse(
                content={"iscommercial": True, "analysisresult": True, "resultdetail": []}, status_code=200
            )

        # 转换违规列表为 API 格式
        result_detail: list[dict[str, Any]] = []
        for violation in check_result.violations:
            # 提取违规详情
            details = violation.violation_details
            original_content = details.original_content

            # 查找文本位置
            start_pos, end_pos = find_text_position(request.text, original_content)

            # 处理 legal_basis（可能是字符串或字典）
            if isinstance(details.legal_basis, dict):
                measures = details.legal_basis.get("source", "") or details.legal_basis.get("article", "")
            else:
                measures = str(details.legal_basis)

            item = ViolationItem(
                content=original_content,
                measures=measures,
                analysis=details.analysis,
                attribution=violation.suggestion,
                risklevel=map_risk_level(violation.risk_level),
                contentStart=start_pos,
                contentEnd=end_pos,
            )
            result_detail.append(item.model_dump())

        response = ReviewResponse(
            iscommercial=True, analysisresult=False, resultdetail=result_detail  # 存在违规
        )

        return JSONResponse(content=response.model_dump(), status_code=200)

    except Exception as e:
        logger.error("审查过程出错: {}", e)
        raise HTTPException(status_code=500, detail=f"审查失败: {str(e)}") from e


@app.get("/health")
async def health_check() -> dict[str, str]:
    """健康检查接口"""
    return {"status": "ok"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8502)
