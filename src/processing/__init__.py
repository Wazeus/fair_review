"""文本处理模块。"""

from .chunk import aggregate_chunks, split_text, split_text_by_model, split_text_by_paragraph
from .embedding import fetch_embeddings_from_api_async, get_embeddings, get_embeddings_async
from .file_loader import load_word
from .preprocess import preprocess_text

__all__ = [
    "split_text_by_model",
    "split_text_by_paragraph",
    "split_text",
    "aggregate_chunks",
    "get_embeddings",
    "get_embeddings_async",
    "fetch_embeddings_from_api_async",
    "load_word",
    "preprocess_text",
]
