from typing import Any

import chromadb
import numpy as np
from loguru import logger

from ..core.config import Config


def _get_db_client(config: Config):
    """获取 ChromaDB 服务器客户端"""
    logger.debug("连接 ChromaDB 服务器: {}:{}", config.chroma_host, config.chroma_port)
    try:
        client = chromadb.HttpClient(
            host=config.chroma_host,
            port=config.chroma_port,
        )
        # 测试连接
        client.heartbeat()
        logger.debug("✅ ChromaDB 服务器连接成功")
        return client
    except Exception as e:
        logger.error("❌ 无法连接到 ChromaDB 服务器 {}:{}", config.chroma_host, config.chroma_port)
        logger.error("错误详情: {}", e)
        logger.info("💡 请确保 ChromaDB 服务器正在运行:")
        logger.info("   uv run python scripts/start_chroma_server.py")
        raise


class Retriever:
    """检索器，仅负责向量召回与按向量距离排序；重排序由调用方（如 workflow）单独完成。"""

    def __init__(self, config: Config) -> None:
        self.config = config
        self._client = _get_db_client(config)

    def _take_top_k(
        self,
        docs: list[dict[str, Any]],
        top_k: int,
        per_collection: bool = False,
        collections: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        """
        从已排序的 docs 中取结果。

        Args:
            docs: 已排序的文档列表
            top_k: 每组取的数量
            per_collection: 是否按来源分组取
            collections: 集合名称列表（per_collection=True 时使用）

        Returns:
            per_collection=False: 直接取前 top_k
            per_collection=True: 每个来源各取前 top_k 后拼接
        """
        if not docs:
            return []
        if not per_collection:
            return docs[:top_k]
        # 按来源分组，每组取前 top_k
        result = []
        collections = collections or []
        for col_name in collections:
            col_docs = [d for d in docs if d["source"] == col_name]
            result.extend(col_docs[:top_k])
        return result

    def retrieve(
        self,
        embedding: list[float] | list[list[float]],
    ) -> list[dict[str, Any]] | list[list[dict[str, Any]]]:
        """
        检索相关文档（仅向量召回 + 按向量距离排序，不包含 rerank）。

        召回模式（Config.retrieve_mode / 环境变量 RETRIEVE_MODE）：
        - "merged": 两库合并后统一按距离排序，共取 top_k 条
        - "per_collection": 每库各取 top_k 条后拼接，共 2*top_k 条

        Args:
            embedding: 查询文本的 embedding 向量（单个）或向量列表（批量）

        Returns:
            单个查询时返回结果列表，批量查询时返回结果列表的列表
            每个结果包含 id, content, metadata, source, vector_distance 等字段
        """
        if not embedding:
            raise ValueError("embedding 不能为空")

        # 统一转换为批量格式处理
        first_elem = embedding[0]

        # 判断是否为批量：检查第一个元素是否是向量（list 或 np.ndarray）
        is_first_elem_vector = False
        if isinstance(first_elem, list):
            is_first_elem_vector = len(first_elem) > 1
        elif isinstance(first_elem, np.ndarray):
            is_first_elem_vector = first_elem.ndim > 0 and first_elem.size > 1
        elif isinstance(first_elem, (int, float)):
            is_first_elem_vector = False  # 标量，不是向量

        # 如果第一个元素是向量，说明 embedding 是批量格式 [vector1, vector2, ...]
        # 如果第一个元素是标量，说明 embedding 是单个向量 [float1, float2, ...]
        is_batch = is_first_elem_vector

        if not is_batch:
            embeddings = [embedding]
        else:
            embeddings = embedding

        client = self._client

        # 批量召回：按查询、按集合存储 [query_idx -> {col_name -> [docs]}]
        batch_recall: list[dict[str, list[dict[str, Any]]]] = [
            {col: [] for col in self.config.chroma_collections} for _ in range(len(embeddings))
        ]

        for col_name in self.config.chroma_collections:
            try:
                collection = client.get_or_create_collection(name=col_name)
                if collection.count() == 0:
                    continue

                results = collection.query(
                    query_embeddings=embeddings,
                    n_results=min(self.config.recall_k_per_collection, collection.count()),
                    include=["documents", "metadatas", "distances"],
                )

                for query_idx in range(len(embeddings)):
                    if results["ids"] and query_idx < len(results["ids"]):
                        for i in range(len(results["ids"][query_idx])):
                            batch_recall[query_idx][col_name].append(
                                {
                                    "id": results["ids"][query_idx][i],
                                    "content": results["documents"][query_idx][i],
                                    "metadata": results["metadatas"][query_idx][i] or {},
                                    "source": col_name,
                                    "vector_distance": results["distances"][query_idx][i],
                                }
                            )
            except Exception as e:
                logger.debug("Error searching {}: {}", col_name, e)

        # 按模式截断（不做 rerank）
        batch_ranked_results: list[list[dict[str, Any]]] = []
        is_per_collection = self.config.retrieve_mode == "per_collection"

        # 根据模式确定截断数量
        truncate_k = self.config.recall_k_per_collection if is_per_collection else self.config.merged_total_k

        for query_idx in range(len(embeddings)):
            # 合并所有来源的文档，按向量距离排序（不做 rerank）
            all_docs = [d for col in self.config.chroma_collections for d in batch_recall[query_idx][col]]
            sorted_docs = sorted(all_docs, key=lambda x: x.get("vector_distance", 0.0))
            # 按模式截取结果
            result = self._take_top_k(
                docs=sorted_docs,
                top_k=truncate_k,
                per_collection=is_per_collection,
                collections=self.config.chroma_collections,
            )
            batch_ranked_results.append(result)

        # 如果是单个查询，返回单个结果列表；否则返回批量结果
        return batch_ranked_results[0] if not is_batch else batch_ranked_results


def warmup(config: Config) -> None:
    """
    预加载模型和初始化数据库连接。
    应在并发执行前调用，避免竞态条件。
    """
    # 预热数据库连接
    retriever = Retriever(config)
    client = retriever._client  # 仅用于 warmup 打印信息
    for col_name in config.chroma_collections:
        try:
            collection = client.get_or_create_collection(name=col_name)
            logger.debug("✅ 已连接集合: {} (文档数: {})", col_name, collection.count())
        except Exception as e:
            logger.debug("⚠️ 连接集合 {} 失败: {}", col_name, e)


def retrieve(
    embedding: list[float] | list[list[float]],
    config: Config,
) -> list[dict[str, Any]] | list[list[dict[str, Any]]]:
    """
    业务层检索函数，仅做向量召回与按距离排序；rerank 由调用方单独完成。

    Args:
        embedding: 查询文本的 embedding 向量（单个）或向量列表（批量）
        config: 配置对象

    Returns:
        单个查询时返回结果列表，批量查询时返回结果列表的列表
        每个结果包含 id, content, metadata, source, vector_distance 等字段
    """
    retriever = Retriever(config)
    return retriever.retrieve(embedding=embedding)


if __name__ == "__main__":
    from dotenv import load_dotenv

    from ..core.config import Config
    from ..processing.embedding import get_embedding

    load_dotenv()
    config = Config()

    query = """
    （一）支持影视拍摄（微短剧）基地建设。整合全市景区景点资源，由各县（区、市）申报并公布微短剧外景拍摄地，对影视企业及创作者免费开放（需提前20日预约）。鼓励各县（区、市）及晋中开发区管委会盘活存量资源资产，免费提供场地，与影视公司合作共建室内拍摄基地。
    """
    query_embedding = get_embedding(query, config=config)
    results = retrieve(query_embedding, config=config)

    logger.debug("\n🔍 查询: {}", query)
    for i, res in enumerate(results):
        score = res.get("vector_distance", 0)
        logger.debug("\n[{}] Score: {:.4f} (Source: {})", i + 1, score, res["source"])
        logger.debug("Content: {}...", res["content"][:100])
