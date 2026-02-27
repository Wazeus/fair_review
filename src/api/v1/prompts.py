"""提示词 CRUD API 端点"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ...prompts_manager import PromptManager

router = APIRouter(prefix="/api/v1/prompts", tags=["prompts"])
_manager = PromptManager()


class PromptItem(BaseModel):
    filename: str = Field(..., description="文件名（含 .md 后缀）")
    size: int = Field(..., description="文件大小（字节）")
    updated_at: str = Field(..., description="最后修改时间")


class PromptContent(BaseModel):
    filename: str = Field(..., description="文件名（含 .md 后缀）")
    content: str = Field(..., description="提示词内容")


class CreateRequest(BaseModel):
    filename: str = Field(..., description="文件名（含 .md 后缀）")
    content: str = Field(..., description="提示词内容")


class UpdateRequest(BaseModel):
    filename: str = Field(..., description="文件名（含 .md 后缀）")
    content: str = Field(..., description="更新后的提示词内容")


class DeleteRequest(BaseModel):
    filename: str = Field(..., description="文件名（含 .md 后缀）")


@router.get("/list", response_model=list[PromptItem])
def list_prompts():
    """列出所有提示词文件"""
    return _manager.list()


@router.get("/{filename}", response_model=PromptContent)
def get_prompt(filename: str):
    """查看指定提示词内容"""
    content = _manager.get(filename)
    if content is None:
        raise HTTPException(status_code=404, detail=f"提示词不存在: {filename}")
    return PromptContent(filename=filename, content=content)


@router.post("/create", response_model=PromptContent, status_code=201)
def create_prompt(req: CreateRequest):
    """创建新提示词"""
    if not req.filename.endswith(".md"):
        raise HTTPException(status_code=422, detail="文件名必须以 .md 结尾")
    if not _manager.create(req.filename, req.content):
        raise HTTPException(status_code=409, detail=f"提示词已存在: {req.filename}")
    return PromptContent(filename=req.filename, content=req.content)


@router.put("/update", response_model=PromptContent)
def update_prompt(req: UpdateRequest):
    """更新提示词内容"""
    if not _manager.update(req.filename, req.content):
        raise HTTPException(status_code=404, detail=f"提示词不存在: {req.filename}")
    return PromptContent(filename=req.filename, content=req.content)


@router.delete("/delete")
def delete_prompt(req: DeleteRequest):
    """删除提示词"""
    if not _manager.delete(req.filename):
        raise HTTPException(status_code=404, detail=f"提示词不存在: {req.filename}")
    return {"deleted": req.filename}
