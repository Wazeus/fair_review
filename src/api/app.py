"""
FastAPI 应用入口
提供文本审查的 HTTP API 接口
"""

from fastapi import FastAPI

from .v1.review import router as review_router
from .v1.mark import router as mark_router
from .v1.prompts import router as prompts_router

# ========== FastAPI 应用 ==========
app = FastAPI(
    title="公平竞争审查 API",
    description="提供政策文本的公平竞争审查服务",
    version="1.0.0",
)

# 注册路由
app.include_router(review_router)
app.include_router(mark_router)
app.include_router(prompts_router)


@app.get("/health")
async def health_check() -> dict[str, str]:
    """健康检查接口"""
    return {"status": "ok"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8502)
