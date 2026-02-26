"""
通过硅基流动 (SiliconFlow) API 获取文本的 embedding

- get_embeddings(texts): 批量查询（1-32条），直接通过 API 联网获取
- fetch_embeddings_async(texts, config): 异步批量查询，支持并发
"""
import asyncio
import json
import os
from pathlib import Path

import httpx
from dotenv import load_dotenv
from loguru import logger

from ..core.config import Config

load_dotenv()


# ========== 硅基流动 API（异步）==========
async def _fetch_embeddings_siliconflow_async(
    texts: list[str],
    api_key: str,
    model: str = "Pro/BAAI/bge-m3",
    base_url: str = "https://api.siliconflow.cn/v1",
    dimensions: int | None = None,
    client: httpx.AsyncClient | None = None,
) -> list[list[float]]:
    """
    通过硅基流动 API 异步获取 embedding

    Args:
        texts: 文本列表（单次最多 32 条）
        api_key: 硅基流动 API Key
        model: 模型名称，默认 Pro/BAAI/bge-m3
        base_url: API 基础 URL
        dimensions: 向量维度（仅 Qwen3 系列支持）
        client: httpx 异步客户端

    Returns:
        embedding 向量列表
    """
    url = f"{base_url.rstrip('/')}/embeddings"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload: dict = {
        "model": model,
        "input": texts,
        "encoding_format": "float",
    }
    # dimensions 仅 Qwen3 系列支持
    if dimensions is not None and "Qwen3" in model:
        payload["dimensions"] = dimensions

    should_close = False
    if client is None:
        client = httpx.AsyncClient(timeout=60.0)
        should_close = True

    try:
        response = await client.post(url, headers=headers, json=payload)
        response.raise_for_status()
        result = response.json()

        # 按 index 排序确保顺序正确
        data_sorted = sorted(result["data"], key=lambda x: x["index"])
        return [item["embedding"] for item in data_sorted]
    finally:
        if should_close:
            await client.aclose()


async def fetch_embeddings_from_api_async(
    texts: list[str],
    config: Config,
    client: httpx.AsyncClient | None = None,
) -> list[list[float]]:
    """
    通过硅基流动 API 异步获取 embedding

    Args:
        texts: 文本列表
        config: 配置对象
        client: httpx 异步客户端

    Returns:
        embedding 向量列表
    """
    if not texts:
        return []

    # 从配置获取 embedding 设置
    base_url = config.embedding_base_url
    api_key = config.embedding_api_key
    model_id = config.embedding_model
    model_name = config.embedding_models_map.get(model_id, model_id)
    dimensions = config.embedding_dimensions

    if not api_key:
        raise ValueError(f"SILICONFLOW_API_KEY 环境变量未设置")

    logger.debug("使用硅基流动 API, 模型: {}, 维度: {}", model_name, dimensions)
    return await _fetch_embeddings_siliconflow_async(
        texts=texts,
        api_key=api_key,
        model=model_name,
        base_url=base_url,
        dimensions=dimensions,
        client=client,
    )


async def get_embeddings_async(
    texts: list[str],
    config: Config | None = None,
) -> list[list[float]]:
    """
    批量获取文本的 embedding（异步并发），直接通过 API 联网获取

    Args:
        texts: 待处理的文本列表
        config: 配置对象，如果为 None 则从环境变量加载

    Returns:
        embedding 向量列表，顺序与输入 texts 一致
    """
    if not texts:
        return []

    if config is None:
        config = Config()

    concurrency = config.api_concurrency

    # 分批查询（每批最多 32 条）
    batch_size = 32
    batches = []
    for batch_start in range(0, len(texts), batch_size):
        batch_end = min(batch_start + batch_size, len(texts))
        batches.append(texts[batch_start:batch_end])

    # 使用信号量控制并发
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


def get_embeddings(texts: list[str], config: Config | None = None) -> list[list[float]]:
    """
    批量获取文本的 embedding（同步版本），直接通过 API 联网获取

    注意：在异步上下文中请使用 get_embeddings_async() 代替

    Args:
        texts: 待处理的文本列表
        config: 配置对象，如果为 None 则从环境变量加载

    Returns:
        embedding 向量列表，顺序与输入 texts 一致
    """
    if not texts:
        return []

    return asyncio.run(get_embeddings_async(texts, config))


def persist_case_embeddings(config: Config | None = None) -> None:
    """
    持久化案例 embedding
    1. 从本地 JSONL 读取案例数据（每行一条记录）
    2. 追加写入 JSONL，每行一条记录，便于中断续跑
    3. 将案例 embedding 持久化到本地 JSONL 文件中

    Args:
        config: 配置对象，如果为 None 则从环境变量加载
    """
    if config is None:
        config = Config()

    from ..utils.paths import OUTPUT_DIR
    input_path = OUTPUT_DIR / "case_embeddings.jsonl"
    output_path = OUTPUT_DIR / "case_embeddings_with_embedding.jsonl"

    # 已处理记录去重集合（按案例 ID + 标注 ID 判断）
    processed_keys: set[tuple[str, str]] = set()
    # 先从已有的输出 JSONL 中加载已处理过的 key
    if output_path.exists():
        with output_path.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                if line.endswith(","):
                    line = line[:-1]
                try:
                    item = json.loads(line)
                except json.JSONDecodeError:
                    continue
                metadata = item.get("metadata", {}) or {}
                key = (
                    str(metadata.get("labeledArticleId", "")),
                    str(metadata.get("labeledAnnoId", "")),
                )
                processed_keys.add(key)

    # 从输入 JSONL 流式读取并写入带 embedding 的 JSONL，便于中断续跑
    with input_path.open("r", encoding="utf-8") as fin, output_path.open("a", encoding="utf-8") as fout:
        for line in fin:
            line = line.strip()
            if not line:
                continue
            if line.endswith(","):
                line = line[:-1]
            try:
                case_embedding = json.loads(line)
            except json.JSONDecodeError:
                continue

            metadata = case_embedding.get("metadata", {}) or {}
            key = (
                str(metadata.get("labeledArticleId", "")),
                str(metadata.get("labeledAnnoId", "")),
            )

            # 已经处理过的记录直接跳过
            if key in processed_keys:
                continue

            # 输入 JSONL 中文本字段为 "document"
            text = case_embedding.get("document", "")
            case_embedding["embedding"] = get_embeddings([text], config=config)[0]

            fout.write(json.dumps(case_embedding, ensure_ascii=False))
            fout.write("\n")


def persist_measure_embeddings(config: Config | None = None) -> None:
    """
    持久化法规措施 embedding
    1. 从本地 JSONL 读取法规措施数据（每行一条记录）
    2. 追加写入 JSONL，每行一条记录，便于中断续跑
    3. 将法规措施 embedding 持久化到本地 JSONL 文件中

    Args:
        config: 配置对象，如果为 None 则从环境变量加载
    """
    if config is None:
        config = Config()

    from ..utils.paths import OUTPUT_DIR
    input_path = OUTPUT_DIR / "measure_embeddings.jsonl"
    output_path = OUTPUT_DIR / "measure_embeddings_with_embedding.jsonl"

    # 已处理记录去重集合（按法规措施 ID 判断）
    processed_keys: set[str] = set()
    if output_path.exists():
        with output_path.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                if line.endswith(","):
                    line = line[:-1]
                try:
                    item = json.loads(line)
                except json.JSONDecodeError:
                    continue
                metadata = item.get("metadata", {}) or {}
                key = str(metadata.get("measures_unifi_id", ""))
                processed_keys.add(key)

    # 从输入 JSONL 流式读取，并将带 embedding 的记录追加写入输出 JSONL
    with input_path.open("r", encoding="utf-8") as fin, output_path.open("a", encoding="utf-8") as fout:
        for line in fin:
            line = line.strip()
            if not line:
                continue
            if line.endswith(","):
                line = line[:-1]
            try:
                measure_embedding = json.loads(line)
            except json.JSONDecodeError:
                continue

            metadata = measure_embedding.get("metadata", {}) or {}
            key = str(metadata.get("measures_unifi_id", ""))

            if key in processed_keys:
                continue

            text = measure_embedding.get("document", "")
            measure_embedding["embedding"] = get_embeddings([text], config=config)[0]

            fout.write(json.dumps(measure_embedding, ensure_ascii=False))
            fout.write("\n")


if __name__ == "__main__":
    # persist_case_embeddings()
    persist_measure_embeddings()
