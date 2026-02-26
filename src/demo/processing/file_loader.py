import logging
from pathlib import Path
from typing import Literal

from langchain_community.document_loaders import Docx2txtLoader

logger = logging.getLogger(__name__)


def load_word(file_path: Path | str, use_ocr_cache: bool = True) -> str:
    """
    加载文档内容

    支持 .pdf、.docx、.doc、.txt、.md 格式

    Args:
        file_path: 文件路径
        use_ocr_cache: PDF 文件是否使用 OCR 缓存

    Returns:
        文档文本内容
    """
    file_path = Path(file_path)
    suffix = file_path.suffix.lower()

    try:
        # 处理 PDF 文件 - 使用 OCR
        if suffix == ".pdf":
            from demo.ocr import paddle_ocr

            result = paddle_ocr(file_path, use_cache=use_ocr_cache)
            if result is None:
                logger.error(f"PDF 识别失败: {file_path}")
                return ""
            return result

        # 处理文本文件 (.txt, .md)
        if suffix in [".txt", ".md"]:
            with open(file_path, encoding="utf-8") as f:
                return f.read()

        # 处理 Word 文件 (.docx, .doc)
        # 使用 Docx2txtLoader，它底层调用的是 docx2txt
        loader = Docx2txtLoader(str(file_path))
        documents = loader.load()

        # 返回合并后的文本内容
        return documents[0].page_content
    except UnicodeDecodeError:
        # 尝试其他编码
        try:
            with open(file_path, encoding="gbk") as f:
                return f.read()
        except Exception:
            pass
        return ""
    except Exception as e:
        logger.error(f"读取文档失败: {e}")
        return ""


def clear_ocr_cache() -> int:
    """清空 OCR 缓存

    Returns:
        删除的缓存文件数量
    """
    from demo.ocr import clear_ocr_cache as _clear_ocr_cache

    return _clear_ocr_cache()


if __name__ == "__main__":
    import sys

    logging.basicConfig(level=logging.INFO)

    if len(sys.argv) > 1:
        test_file = sys.argv[1]
    else:
        from ..utils.paths import TEST_DOCS_DIR
        test_file = TEST_DOCS_DIR / "test_001.docx"

    content = load_word(test_file)
    if content:
        print(f"文件内容 ({len(content)} 字符):\n")
        print(content[:500] + "..." if len(content) > 500 else content)
    else:
        print("读取失败")
