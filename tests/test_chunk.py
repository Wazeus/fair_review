"""测试 chunk 模块，打印切分前后的对比"""

import sys
from pathlib import Path

# 添加 src 到路径
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from src.demo.processing.chunk import split_text, split_text_by_model
from src.demo.processing.file_loader import load_word


def print_text_preview(text: str, max_chars: int = 200) -> str:
    """打印文本预览"""
    if len(text) > max_chars:
        return text[:max_chars] + f"... (共 {len(text)} 字符)"
    return text


def test_chunk_file(file_path: Path, show_full_chunks: bool = True):
    """
    测试单个文件的 chunk 切分

    Args:
        file_path: 文件路径
        show_full_chunks: 是否显示完整的 chunk 内容
    """
    print(f"\n{'=' * 80}")
    print(f"文件: {file_path.name}")
    print(f"{'=' * 80}\n")

    # 加载文档
    doc_content = load_word(file_path)

    # 打印原文预览
    print("【原文预览】")
    print(f"总字符数: {len(doc_content)}")
    print(f"内容预览:\n{print_text_preview(doc_content)}\n")
    print(f"{'-' * 80}\n")

    # 执行切分
    chunks = split_text_by_model(doc_content)

    # 打印切分结果
    print("【切分结果】")
    print(f"Chunk 数量: {len(chunks)}\n")

    for i, chunk in enumerate(chunks, 1):
        print(f"--- Chunk {i} ---")
        # 显示完整内容
        print(f"{chunk}")

        print()

    return chunks


def main():
    """主函数"""
    default_docs_dir = Path(__file__).parent.parent / "default_docs"

    if not default_docs_dir.exists():
        print(f"错误: 目录不存在 {default_docs_dir}")
        return

    # 获取所有 .docx 文件
    doc_files = sorted(default_docs_dir.glob("*.docx"))

    if not doc_files:
        print(f"错误: {default_docs_dir} 中没有找到 .docx 文件")
        return

    print(f"找到 {len(doc_files)} 个文档文件")

    # 测试每个文件
    for doc_file in doc_files:
        test_chunk_file(doc_file, show_full_chunks=True)


if __name__ == "__main__":
    main()
