"""Rerank 模块：通过硅基流动 API 进行重排序。"""

from typing import Any

import httpx
from loguru import logger

from ..core.config import Config


# ========== 同步 API（兼容旧代码）==========
def _fetch_rerank_siliconflow(
    query: str,
    documents: list[str],
    api_key: str,
    model: str = "BAAI/bge-reranker-v2-m3",
    base_url: str = "https://api.siliconflow.cn/v1",
    top_n: int | None = None,
) -> list[dict[str, Any]]:
    """
    通过硅基流动 API 进行重排序（同步版本）

    Args:
        query: 查询文本
        documents: 文档列表
        api_key: 硅基流动 API Key
        model: 模型名称
        base_url: API 基础 URL
        top_n: 返回的文档数量，None 表示返回全部

    Returns:
        重排序结果列表，每项包含 index, relevance_score
    """
    import requests

    url = f"{base_url.rstrip('/')}/rerank"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload: dict[str, Any] = {
        "model": model,
        "query": query,
        "documents": documents,
        "return_documents": False,
    }
    if top_n is not None:
        payload["top_n"] = top_n

    response = requests.post(url, headers=headers, json=payload, timeout=60)
    response.raise_for_status()
    result = response.json()

    return result.get("results", [])


# ========== 异步 API ==========
async def _fetch_rerank_siliconflow_async(
    query: str,
    documents: list[str],
    api_key: str,
    model: str = "BAAI/bge-reranker-v2-m3",
    base_url: str = "https://api.siliconflow.cn/v1",
    top_n: int | None = None,
    client: httpx.AsyncClient | None = None,
) -> list[dict[str, Any]]:
    """
    通过硅基流动 API 进行重排序（异步版本）

    Args:
        query: 查询文本
        documents: 文档列表
        api_key: 硅基流动 API Key
        model: 模型名称
        base_url: API 基础 URL
        top_n: 返回的文档数量，None 表示返回全部
        client: httpx 异步客户端

    Returns:
        重排序结果列表，每项包含 index, relevance_score
    """
    url = f"{base_url.rstrip('/')}/rerank"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload: dict[str, Any] = {
        "model": model,
        "query": query,
        "documents": documents,
        "return_documents": False,
    }
    if top_n is not None:
        payload["top_n"] = top_n

    should_close = False
    if client is None:
        client = httpx.AsyncClient(timeout=60.0)
        should_close = True

    try:
        response = await client.post(url, headers=headers, json=payload)
        response.raise_for_status()
        result = response.json()
        return result.get("results", [])
    finally:
        if should_close:
            await client.aclose()


async def rerank_from_api_async(
    query: str,
    documents: list[str],
    config: Config,
    top_n: int | None = None,
) -> list[tuple[int, float]]:
    """
    通过硅基流动 API 进行重排序（异步版本）

    Args:
        query: 查询文本
        documents: 文档列表
        config: 配置对象
        top_n: 返回的文档数量，None 表示返回全部

    Returns:
        重排序结果列表，每项为 (原始索引, 相关性分数)，按分数降序排列
    """
    if not documents:
        return []

    # 从配置获取 rerank 设置
    base_url = config.rerank_base_url
    api_key = config.rerank_api_key
    model_id = config.rerank_model
    model_name = config.rerank_models_map.get(model_id, model_id)

    if not api_key:
        raise ValueError("SILICONFLOW_API_KEY 环境变量未设置")

    logger.debug("使用硅基流动 Rerank API, 模型: {}, 文档数: {}", model_name, len(documents))

    results = await _fetch_rerank_siliconflow_async(
        query=query,
        documents=documents,
        api_key=api_key,
        model=model_name,
        base_url=base_url,
        top_n=top_n,
    )

    # 返回 (index, score) 列表，按分数降序排列
    return [(item["index"], item["relevance_score"]) for item in results]


def rerank_from_api(
    query: str,
    documents: list[str],
    config: Config,
    top_n: int | None = None,
) -> list[tuple[int, float]]:
    """
    通过硅基流动 API 进行重排序（同步版本）

    Args:
        query: 查询文本
        documents: 文档列表
        config: 配置对象
        top_n: 返回的文档数量，None 表示返回全部

    Returns:
        重排序结果列表，每项为 (原始索引, 相关性分数)，按分数降序排列
    """
    if not documents:
        return []

    # 从配置获取 rerank 设置
    base_url = config.rerank_base_url
    api_key = config.rerank_api_key
    model_id = config.rerank_model
    model_name = config.rerank_models_map.get(model_id, model_id)

    if not api_key:
        raise ValueError("SILICONFLOW_API_KEY 环境变量未设置")

    logger.debug("使用硅基流动 Rerank API, 模型: {}, 文档数: {}", model_name, len(documents))

    results = _fetch_rerank_siliconflow(
        query=query,
        documents=documents,
        api_key=api_key,
        model=model_name,
        base_url=base_url,
        top_n=top_n,
    )

    # 返回 (index, score) 列表，按分数降序排列
    return [(item["index"], item["relevance_score"]) for item in results]


async def rerank_async(
    query: str | None,
    docs: list[dict[str, Any]],
    config: Config | None = None,
    top_n: int | None = None,
) -> list[dict[str, Any]]:
    """
    对 docs 进行重排序（业务函数，异步版本）。

    有 query 时使用硅基流动 API 打分并按 rerank_score 降序；
    无 query 时按 vector_distance 升序（仅向量距离）。

    Args:
        query: 查询文本，None 表示不使用 rerank，仅按向量距离排序
        docs: 文档列表，每项需包含 "content"，可选 "vector_distance"
        config: 配置对象，如果为 None 则从环境变量加载
        top_n: 返回的文档数量，None 表示返回全部

    Returns:
        排序后的文档列表（原地写入 rerank_score，并按分数排序）
    """
    if not docs:
        return []
    if query is None:
        return sorted(docs, key=lambda x: x.get("vector_distance", 0.0))

    if config is None:
        config = Config()

    # 提取文档内容
    documents = [d["content"] for d in docs]

    # 调用 API 进行重排序
    results = await rerank_from_api_async(query, documents, config, top_n)

    # 将分数写入文档
    score_map = {idx: score for idx, score in results}
    for i, doc in enumerate(docs):
        doc["rerank_score"] = score_map.get(i, 0.0)

    # 按分数降序排序
    return sorted(docs, key=lambda x: x["rerank_score"], reverse=True)


def rerank(
    query: str | None,
    docs: list[dict[str, Any]],
    config: Config | None = None,
    top_n: int | None = None,
) -> list[dict[str, Any]]:
    """
    对 docs 进行重排序（业务函数，同步版本）。

    有 query 时使用硅基流动 API 打分并按 rerank_score 降序；
    无 query 时按 vector_distance 升序（仅向量距离）。

    Args:
        query: 查询文本，None 表示不使用 rerank，仅按向量距离排序
        docs: 文档列表，每项需包含 "content"，可选 "vector_distance"
        config: 配置对象，如果为 None 则从环境变量加载
        top_n: 返回的文档数量，None 表示返回全部

    Returns:
        排序后的文档列表（原地写入 rerank_score，并按分数排序）
    """
    if not docs:
        return []
    if query is None:
        return sorted(docs, key=lambda x: x.get("vector_distance", 0.0))

    if config is None:
        config = Config()

    # 提取文档内容
    documents = [d["content"] for d in docs]

    # 调用 API 进行重排序
    results = rerank_from_api(query, documents, config, top_n)

    # 将分数写入文档
    score_map = {idx: score for idx, score in results}
    for i, doc in enumerate(docs):
        doc["rerank_score"] = score_map.get(i, 0.0)

    # 按分数降序排序
    return sorted(docs, key=lambda x: x["rerank_score"], reverse=True)


def preload_reranker_async() -> None:
    """
    预加载 Rerank 模型。
    由于当前使用 API 模式，此函数仅为了兼容接口，不执行实际加载。
    """
    logger.info("Using API-based reranker, skipping local model preload.")
