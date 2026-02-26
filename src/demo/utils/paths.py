"""
路径工具模块
提供统一的路径处理函数，确保所有模块使用相同的路径逻辑
"""

import os
from pathlib import Path


def get_project_root() -> Path:
    """
    获取项目根目录
    
    通过向上查找找到包含 api.py 的目录
    
    Returns:
        项目根目录的 Path 对象
    """
    # 从当前文件开始向上查找
    current_file = Path(__file__).resolve()
    
    # 向上查找找到项目根目录（包含api.py的目录）
    # 当前文件在 src/demo/utils/paths.py
    # 项目根目录在 src/demo/utils/../../../
    project_root = current_file.parent.parent.parent.parent
    
    return project_root


def get_absolute_path(relative_path: str) -> Path:
    """
    获取项目中的绝对路径
    
    Args:
        relative_path: 相对于项目根目录的相对路径
        
    Returns:
        绝对路径的 Path 对象
    """
    project_root = get_project_root()
    return project_root / relative_path


# 常用路径常量
PROJECT_ROOT = get_project_root()
CHUNK_MODEL_PATH = get_absolute_path("chunk_model")
PROMPTS_DIR = get_absolute_path("prompts")
BASE_DATA_DIR = get_absolute_path("base_data")
CHROMA_DB_DIR = get_absolute_path("chroma_db")
EMBEDDING_DATA_DIR = get_absolute_path("embedding_data")
LOGS_DIR = get_absolute_path("logs")
DEFAULT_DOCS_DIR = get_absolute_path("default_docs")
OUTPUT_DIR = get_absolute_path("output")
LLM_OUTPUTS_DIR = get_absolute_path("llm_outputs")
TEST_DOCS_DIR = get_absolute_path("test_docs")


def ensure_directory_exists(path: Path) -> Path:
    """
    确保目录存在，如果不存在则创建
    
    Args:
        path: 目录路径
        
    Returns:
        目录路径
    """
    if not path.exists():
        path.mkdir(parents=True, exist_ok=True)
    return path


# 确保常用目录存在
ensure_directory_exists(OUTPUT_DIR)
ensure_directory_exists(LLM_OUTPUTS_DIR)
ensure_directory_exists(LOGS_DIR)