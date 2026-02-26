"""
初始化 ChromaDB 数据 - 将案例和措施数据导入向量数据库
使用方法: uv run python scripts/init_chroma_data.py

特性：
- 从原始 JSONL 文件读取数据
- 调用 API 实时获取 embedding（支持不同维度模型测试）
- 使用协程并发获取 embedding，提高导入效率
- 自动检测并删除已有集合，重新导入
"""

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

import chromadb
from dotenv import load_dotenv
from loguru import logger
import traceback
# 添加 src 到路径
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from create_vector_db.case_loader import CaseLoader
from create_vector_db.measure_loader import MeasureLoader
from src.demo.core.config import Config
from src.demo.processing.embedding import fetch_embeddings_from_api_async

load_dotenv()
config = Config()


def convert_raw_data_to_jsonl():
    """将原始数据转换为 embedding 格式的 JSONL 文件"""
    logger.info("🔄 开始转换原始数据...")
    
    # 使用项目根目录的绝对路径
    project_root = config.root_path
    embedding_dir = project_root / "embedding_data"
    embedding_dir.mkdir(exist_ok=True)

    # 1. 转换案例数据
    try:
        case_dir = project_root / "base_data" / "cases"
        if case_dir.exists():
            case_loader = CaseLoader(case_dir)
            cases = case_loader.load_all()
            # 指定输出文件路径
            output_file = embedding_dir / "case_embeddings.jsonl"
            case_loader.convert_to_case_embeddings(cases, output_file)
            logger.info(f"✅ 已转换 {len(cases)} 条案例数据")
        else:
            logger.warning(f"⚠️ 未找到案例数据目录: {case_dir}")
    except Exception as e:
        traceback.print_exc()
        logger.error(f"❌ 转换案例数据失败: {e}")

    # 2. 转换措施数据
    try:
        measure_file = project_root / "base_data" / "annotation_policy_relation.json"
        if measure_file.exists():
            measure_loader = MeasureLoader(measure_file)
            measures = measure_loader.load_all()
            measure_embeddings = measure_loader.convert_to_rule_embeddings(measures)

            # MeasureLoader 内部不保存，需要手动保存
            output_file = embedding_dir / "measure_embeddings.jsonl"
            with output_file.open("w", encoding="utf-8") as f:
                serializable = [embedding.model_dump(by_alias=True) for embedding in measure_embeddings]
                for embedding in serializable:
                    f.write(json.dumps(embedding, ensure_ascii=False) + "\n")
            logger.info(f"✅ 已转换 {len(measures)} 条法规措施数据")
        else:
            logger.warning(f"⚠️ 未找到法规措施文件: {measure_file}")
    except Exception as e:
        logger.error(f"❌ 转换法规措施数据失败: {e}")


def _get_chroma_client():
    """获取 ChromaDB 服务器客户端"""
    host = os.getenv("CHROMA_HOST", config.chroma_host)
    port = int(os.getenv("CHROMA_PORT", config.chroma_port))
    logger.debug("连接 ChromaDB 服务器: {}:{}", host, port)
    try:
        client = chromadb.HttpClient(host=host, port=port)
        client.heartbeat()
        logger.debug("✅ ChromaDB 服务器连接成功")
        return client
    except Exception as e:
        logger.error("❌ 无法连接到 ChromaDB 服务器 {}:{}", host, port)
        logger.error("错误详情: {}", e)
        logger.info("💡 请确保 ChromaDB 服务器正在运行")
        raise


def _load_jsonl_documents(file_path: Path) -> list[dict]:
    """
    从 JSONL 文件加载数据

    Returns:
        包含 document, metadata, id 的字典列表
    """
    documents = []

    if not file_path.exists():
        logger.error("❌ 找不到文件: {}", file_path)
        return documents

    with file_path.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                data = json.loads(line)
                documents.append(data)
            except json.JSONDecodeError as e:
                logger.warning("⚠️ 跳过无效的 JSON 行: {}", e)
                continue

    logger.info("📄 从 {} 加载了 {} 条数据", file_path.name, len(documents))
    return documents


async def _fetch_batch_embeddings(
    batches: list[list[str]],
) -> list[list[float]]:
    """
    并发获取多批次 embedding

    Args:
        batches: 文本批次列表

    Returns:
        所有批次的 embedding，按原始顺序合并
    """
    concurrency = config.api_concurrency
    semaphore = asyncio.Semaphore(concurrency)

    async def fetch_with_semaphore(batch_texts: list[str], idx: int) -> tuple[int, list[list[float]]]:
        async with semaphore:
            logger.debug("🌐 联网查询 {} 条 embedding [{}/{}]", len(batch_texts), idx + 1, len(batches))
            result = await fetch_embeddings_from_api_async(batch_texts, config)
            return idx, result

    # 创建异步任务
    tasks = [fetch_with_semaphore(batch, idx) for idx, batch in enumerate(batches)]

    # 并发执行所有任务
    results = await asyncio.gather(*tasks)

    # 按原始顺序合并结果
    all_embeddings: list[list[float]] = []
    for _, batch_embeddings in sorted(results, key=lambda x: x[0]):
        all_embeddings.extend(batch_embeddings)

    return all_embeddings


async def add_case_embedding_async(
    chroma_client,
    source_file: Path | None = None,
    force: bool = False,
) -> None:
    """
    异步导入案例数据到 ChromaDB

    Args:
        chroma_client: ChromaDB 客户端
        source_file: 源 JSONL 文件路径
        force: 是否强制删除已有集合并重新导入
    """
    if source_file is None:
        source_file = config.root_path / "embedding_data" / "case_embeddings.jsonl"

    collection_name = "cases"

    # 检查是否已有数据
    if force:
        try:
            chroma_client.delete_collection(name=collection_name)
            logger.info("🗑️ 已删除原有 {} 集合", collection_name)
        except Exception:
            pass

    collection = chroma_client.get_or_create_collection(name=collection_name)
    existing_count = collection.count()

    if existing_count > 0 and not force:
        logger.info("cases 集合已有 {} 条数据，跳过导入（使用 --force 强制重新导入）", existing_count)
        return

    # 加载数据
    documents_data = _load_jsonl_documents(source_file)
    if not documents_data:
        logger.error("❌ 没有可导入的案例数据")
        return

    logger.info("🚀 开始导入案例数据...")
    logger.info(
        "使用模型: {}, 维度: {}, 并发数: {}",
        config.embedding_model,
        config.embedding_dimensions,
        config.api_concurrency,
    )

    # 批量处理
    batch_size = 32  # API 限制
    total = len(documents_data)

    # 准备所有批次
    all_batches = []
    all_metadatas = []
    all_ids = []

    for idx in range(0, total, batch_size):
        batch = documents_data[idx : idx + batch_size]
        batch_texts = []
        batch_metadatas = []
        batch_ids = []

        for data in batch:
            text = data.get("document", "")
            metadata = data.get("metadata", {})

            # 生成唯一 ID
            doc_id = metadata.get("labeled_anno_id") or metadata.get("id") or f"case_{idx}_{len(batch_ids)}"

            batch_texts.append(text)
            batch_metadatas.append(metadata)
            batch_ids.append(doc_id)

        all_batches.append(batch_texts)
        all_metadatas.append(batch_metadatas)
        all_ids.append(batch_ids)

    # 并发获取所有 embeddings
    logger.info("🌐 并发获取 {} 批次 embeddings...", len(all_batches))
    all_embeddings = await _fetch_batch_embeddings(all_batches)

    # 合并数据并分批存入 ChromaDB
    merged_metadatas = []
    merged_ids = []
    merged_documents = []

    for batch_idx, batch_metadatas in enumerate(all_metadatas):
        batch_texts = all_batches[batch_idx]
        batch_ids = all_ids[batch_idx]
        merged_metadatas.extend(batch_metadatas)
        merged_ids.extend(batch_ids)
        merged_documents.extend(batch_texts)

    # 分批存储到 ChromaDB（ChromaDB add 操作也支持批量）
    add_batch_size = 1000
    for idx in range(0, len(merged_ids), add_batch_size):
        end_idx = min(idx + add_batch_size, len(merged_ids))
        collection.add(
            ids=merged_ids[idx:end_idx],
            embeddings=all_embeddings[idx:end_idx],
            documents=merged_documents[idx:end_idx],
            metadatas=merged_metadatas[idx:end_idx],
        )
        logger.debug("✅ 已导入 {} 条案例数据", end_idx - idx)

    logger.info("✅ 案例数据导入完成，共 {} 条", total)


def add_case_embedding(
    chroma_client,
    source_file: Path | None = None,
    force: bool = False,
) -> None:
    """
    导入案例数据到 ChromaDB（同步包装）

    Args:
        chroma_client: ChromaDB 客户端
        source_file: 源 JSONL 文件路径
        force: 是否强制删除已有集合并重新导入
    """
    asyncio.run(add_case_embedding_async(chroma_client, source_file, force))


async def add_measure_embedding_async(
    chroma_client,
    source_file: Path | None = None,
    force: bool = False,
) -> None:
    """
    异步导入措施数据到 ChromaDB

    Args:
        chroma_client: ChromaDB 客户端
        source_file: 源 JSONL 文件路径
        force: 是否强制删除已有集合并重新导入
    """
    if source_file is None:
        source_file = config.root_path / "embedding_data" / "measure_embeddings.jsonl"

    collection_name = "measures"

    # 检查是否已有数据
    if force:
        try:
            chroma_client.delete_collection(name=collection_name)
            logger.info("🗑️ 已删除原有 {} 集合", collection_name)
        except Exception:
            pass

    collection = chroma_client.get_or_create_collection(name=collection_name)
    existing_count = collection.count()

    if existing_count > 0 and not force:
        logger.info(
            "measures 集合已有 {} 条数据，跳过导入（使用 --force 强制重新导入）",
            existing_count,
        )
        return

    # 加载数据
    documents_data = _load_jsonl_documents(source_file)
    if not documents_data:
        logger.error("❌ 没有可导入的措施数据")
        return

    logger.info("🚀 开始导入措施数据...")
    logger.info(
        "使用模型: {}, 维度: {}, 并发数: {}",
        config.embedding_model,
        config.embedding_dimensions,
        config.api_concurrency,
    )

    # 批量处理
    batch_size = 32  # API 限制
    total = len(documents_data)

    # 准备所有批次
    all_batches = []
    all_metadatas = []
    all_ids = []

    for idx in range(0, total, batch_size):
        batch = documents_data[idx : idx + batch_size]
        batch_texts = []
        batch_metadatas = []
        batch_ids = []

        for data in batch:
            text = data.get("document", "")
            metadata = data.get("metadata", {})

            # 生成唯一 ID
            doc_id = metadata.get("measures_unifi_id") or metadata.get("id") or f"measure_{idx}_{len(batch_ids)}"

            batch_texts.append(text)
            batch_metadatas.append(metadata)
            batch_ids.append(doc_id)

        all_batches.append(batch_texts)
        all_metadatas.append(batch_metadatas)
        all_ids.append(batch_ids)

    # 并发获取所有 embeddings
    logger.info("🌐 并发获取 {} 批次 embeddings...", len(all_batches))
    all_embeddings = await _fetch_batch_embeddings(all_batches)

    # 合并数据并分批存入 ChromaDB
    merged_metadatas = []
    merged_ids = []
    merged_documents = []

    for batch_idx, batch_metadatas in enumerate(all_metadatas):
        batch_texts = all_batches[batch_idx]
        batch_ids = all_ids[batch_idx]
        merged_metadatas.extend(batch_metadatas)
        merged_ids.extend(batch_ids)
        merged_documents.extend(batch_texts)

    # 分批存储到 ChromaDB
    add_batch_size = 1000
    for idx in range(0, len(merged_ids), add_batch_size):
        end_idx = min(idx + add_batch_size, len(merged_ids))
        collection.add(
            ids=merged_ids[idx:end_idx],
            embeddings=all_embeddings[idx:end_idx],
            documents=merged_documents[idx:end_idx],
            metadatas=merged_metadatas[idx:end_idx],
        )
        logger.debug("✅ 已导入 {} 条措施数据", end_idx - idx)

    logger.info("✅ 措施数据导入完成，共 {} 条", total)


def add_measure_embedding(
    chroma_client,
    source_file: Path | None = None,
    force: bool = False,
) -> None:
    """
    导入措施数据到 ChromaDB（同步包装）

    Args:
        chroma_client: ChromaDB 客户端
        source_file: 源 JSONL 文件路径
        force: 是否强制删除已有集合并重新导入
    """
    asyncio.run(add_measure_embedding_async(chroma_client, source_file, force))


async def add_both_async(
    chroma_client,
    case_source_file: Path | None = None,
    measure_source_file: Path | None = None,
    force: bool = False,
) -> None:
    """
    并发导入案例和措施数据到 ChromaDB

    Args:
        chroma_client: ChromaDB 客户端
        case_source_file: 案例源 JSONL 文件路径
        measure_source_file: 措施源 JSONL 文件路径
        force: 是否强制删除已有集合并重新导入
    """
    case_task = add_case_embedding_async(chroma_client, case_source_file, force)
    measure_task = add_measure_embedding_async(chroma_client, measure_source_file, force)

    await asyncio.gather(case_task, measure_task)


def main():
    parser = argparse.ArgumentParser(description="初始化 ChromaDB 向量数据库（支持并发）")
    parser.add_argument(
        "--force",
        action="store_true",
        help="强制删除已有集合并重新导入",
    )
    parser.add_argument(
        "--cases-only",
        action="store_true",
        help="仅导入案例数据",
    )
    parser.add_argument(
        "--measures-only",
        action="store_true",
        help="仅导入措施数据",
    )
    args = parser.parse_args()

    logger.info("📋 当前配置:")
    logger.info("  - Embedding 模型: {}", config.embedding_model)
    logger.info("  - Embedding 维度: {}", config.embedding_dimensions)
    logger.info("  - API Base URL: {}", config.embedding_base_url)
    logger.info("  - API 并发数: {}", config.api_concurrency)

    client = _get_chroma_client()

    # 先进行数据转换
    if not args.cases_only and not args.measures_only:
        convert_raw_data_to_jsonl()
    elif args.cases_only:
        # 仅转换案例
        pass  # 暂不细分，统一转换或者根据参数调整，这里简单起见，如果指定了only，也许应该也转换对应的数据？
        # 为了简单和稳健，总是尝试转换数据，除非显式跳过？
        # 但用户的指令是 "先从base_data转化为 embedding_data，然后再进行后面的逻辑"
        # 既然是初始化脚本，确保数据最新是合理的。
        convert_raw_data_to_jsonl()
    elif args.measures_only:
        convert_raw_data_to_jsonl()

    # 如果同时导入两个集合，使用并发
    if not args.cases_only and not args.measures_only:
        logger.info("🚀 并发导入案例和措施数据...")
        asyncio.run(add_both_async(client, force=args.force))
    elif not args.measures_only:
        add_case_embedding(client, force=args.force)
    elif not args.cases_only:
        add_measure_embedding(client, force=args.force)

    logger.info("🎉 所有数据导入完成！")


if __name__ == "__main__":
    main()
