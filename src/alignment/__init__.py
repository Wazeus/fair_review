"""对齐工具模块。"""

from .law_aligner import align_legal_basis
from .text_aligner import align_to_original

__all__ = [
    "align_to_original",
    "align_legal_basis",
]
