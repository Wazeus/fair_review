"""工具函数模块。"""

from .lsc import parse_card_lm_output, parse_lm_output, sub_useless_tag
from .paths import (
    BASE_DATA_DIR,
    CHROMA_DB_DIR,
    CHUNK_MODEL_PATH,
    DEFAULT_DOCS_DIR,
    EMBEDDING_DATA_DIR,
    LLM_OUTPUTS_DIR,
    LOGS_DIR,
    OUTPUT_DIR,
    PROJECT_ROOT,
    PROMPTS_DIR,
    TEST_DOCS_DIR,
    ensure_directory_exists,
    get_absolute_path,
    get_project_root,
)
from .stats import (
    StatisticsResult,
    calculate_consistency,
    calculate_statistics,
    load_actual_violations,
    print_statistics,
)

__all__ = [
    "PROJECT_ROOT",
    "CHUNK_MODEL_PATH",
    "PROMPTS_DIR",
    "BASE_DATA_DIR",
    "CHROMA_DB_DIR",
    "EMBEDDING_DATA_DIR",
    "LOGS_DIR",
    "DEFAULT_DOCS_DIR",
    "OUTPUT_DIR",
    "LLM_OUTPUTS_DIR",
    "TEST_DOCS_DIR",
    "get_project_root",
    "get_absolute_path",
    "ensure_directory_exists",
    "StatisticsResult",
    "load_actual_violations",
    "calculate_statistics",
    "calculate_consistency",
    "print_statistics",
    "sub_useless_tag",
    "parse_lm_output",
    "parse_card_lm_output",
]
