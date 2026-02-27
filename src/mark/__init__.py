"""LLM 结果标注模块。

该模块用于对 LLM 输出的审查结果进行标注，支持 0-100 整数评分制。
"""

from .marker import Marker, mark_result
from .models import MarkRequest, MarkResult

__all__ = [
    "MarkRequest",
    "MarkResult",
    "Marker",
    "mark_result",
]
