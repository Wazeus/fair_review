"""审查工作流模块，包含文档审查的核心流程"""

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from loguru import logger

from ..processing.chunk import split_text
from ..processing.preprocess import preprocess_text
from ..processing.embedding import get_embeddings, get_embeddings_async
from ..processing.file_loader import load_word
from ..retrieval.rerank import rerank_async
from ..retrieval.retrieve import Retriever, warmup
from ..db import ViolationRepository
from .checker_flexible import FlexibleChecker, get_default_model_id, get_model_config
from .config import Config
from .models import CheckResult, Violation

# 进度回调类型: (step_name, progress_ratio, message)
ProgressCallback = Callable[[str, float, str], None]


@dataclass
class ChunkTask:
    """单个待审查 chunk 的数据模型"""

    document_id: str
    chunk_id: str
    content: str
    query: str
    embedding: list[float] | None = None
    retrieved_docs: list[dict[str, Any]] | None = None  # 召回结果，供 rerank 使用
    context: str | None = None
    result: dict[str, Any] | None = None


def generate_embeddings_sync(chunk_tasks: list[ChunkTask], config: Config) -> list[ChunkTask]:
    """
    第一步：批量生成所有 chunk 的 embeddings（同步版本）

    Args:
        chunk_tasks: chunk 任务列表
        config: 配置对象

    Returns:
        成功生成 embedding 的 chunk 任务列表
    """
    logger.debug("步骤 1/4: 批量生成 {} 个 embeddings...", len(chunk_tasks))

    # 提取所有 chunk 的文本内容
    texts = [task.content for task in chunk_tasks]

    try:
        # 批量查询
        embeddings = get_embeddings(texts, config=config)

        # 将 embeddings 赋值给对应的 task
        for task, embedding in zip(chunk_tasks, embeddings, strict=True):
            task.embedding = embedding
            logger.debug("[{}-{}] embedding 生成完成", task.document_id, task.chunk_id)

    except Exception as e:
        logger.error("批量 embedding 生成失败: {}", e)
        return []

    # 过滤掉失败的 embedding（如果有）
    valid_tasks = [task for task in chunk_tasks if task.embedding is not None]
    if not valid_tasks:
        logger.debug("所有 chunk 的 embedding 生成失败，无法继续。")
        return []

    logger.debug("成功生成 {} 个 embedding，开始批量召回...", len(valid_tasks))
    return valid_tasks


async def generate_embeddings_async(chunk_tasks: list[ChunkTask], config: Config) -> list[ChunkTask]:
    """
    第一步：批量生成所有 chunk 的 embeddings（异步版本）

    Args:
        chunk_tasks: chunk 任务列表
        config: 配置对象

    Returns:
        成功生成 embedding 的 chunk 任务列表
    """
    logger.debug("步骤 1/4: 批量生成 {} 个 embeddings...", len(chunk_tasks))

    # 提取所有 chunk 的文本内容
    texts = [task.content for task in chunk_tasks]

    try:
        # 批量查询（异步）
        embeddings = await get_embeddings_async(texts, config=config)

        # 将 embeddings 赋值给对应的 task
        for task, embedding in zip(chunk_tasks, embeddings, strict=True):
            task.embedding = embedding
            logger.debug("[{}-{}] embedding 生成完成", task.document_id, task.chunk_id)

    except Exception as e:
        logger.error("批量 embedding 生成失败: {}", e)
        return []

    # 过滤掉失败的 embedding（如果有）
    valid_tasks = [task for task in chunk_tasks if task.embedding is not None]
    if not valid_tasks:
        logger.debug("所有 chunk 的 embedding 生成失败，无法继续。")
        return []

    logger.debug("成功生成 {} 个 embedding，开始批量召回...", len(valid_tasks))
    return valid_tasks


def batch_retrieve(chunk_tasks: list[ChunkTask], retriever: Retriever, config: Config) -> None:
    """
    第二步：批量召回（仅向量召回 + 按距离排序，不包含 rerank）。
    过滤后无相关文档的 chunk 会从列表中移除，不进入后续 rerank/check。

    Args:
        chunk_tasks: chunk 任务列表（必须已包含 embedding），会被原地过滤
        retriever: 检索器实例
        config: 配置对象（用于向量距离阈值）
    """
    logger.debug("步骤 2/4: 批量召回 {} 个查询...", len(chunk_tasks))
    embeddings = [task.embedding for task in chunk_tasks]  # type: ignore[list-item]
    batch_results = retriever.retrieve(embedding=embeddings)
    threshold = config.vector_distance_relevance_threshold

    for idx, task in enumerate(chunk_tasks):
        raw_docs = batch_results[idx] or []
        # 过滤：仅保留向量距离 <= 阈值的文档
        task.retrieved_docs = [
            d for d in raw_docs if d.get("vector_distance") is not None and d["vector_distance"] <= threshold
        ]
        if not task.retrieved_docs:
            logger.debug(
                "[{}-{}] 向量距离均 > {}，chunk 完全无关，跳过后续全部步骤",
                task.document_id,
                task.chunk_id,
                threshold,
            )

    # 移除无相关文档的 chunk，使其不进入 rerank 与 check
    chunk_tasks[:] = [t for t in chunk_tasks if t.retrieved_docs]


async def batch_rerank(chunk_tasks: list[ChunkTask], config: Config) -> None:
    """
    第三步：对召回结果做 rerank，并根据模式保留指定数量（异步并发）

    Args:
        chunk_tasks: chunk 任务列表（必须已包含 retrieved_docs）
        config: 配置对象
    """
    logger.debug("步骤 3/4: 批量 rerank {} 个查询...", len(chunk_tasks))

    is_per_collection = config.retrieve_mode == "per_collection"
    # 根据模式确定保留数量
    keep_k = config.keep_per_source if is_per_collection else config.final_total_k

    # 过滤出需要 rerank 的任务（文档数 > keep_k 且有 query）
    need_rerank_tasks = [
        task for task in chunk_tasks if task.retrieved_docs and len(task.retrieved_docs) > keep_k and task.query
    ]

    # 对于不需要 rerank 的任务，直接设置 context
    for task in chunk_tasks:
        docs = task.retrieved_docs or []
        if not docs:
            task.context = ""
        elif len(docs) <= keep_k or not task.query:
            task.context = "\n\n".join([f"【{res['source']}】{res['content']}" for res in docs])
            if len(docs) <= keep_k:
                logger.debug(
                    "[{}-{}] 跳过 rerank，最终使用 {} 条: {}",
                    task.document_id,
                    task.chunk_id,
                    len(docs),
                    [res.get("id") for res in docs],
                )

    # 并发执行 rerank（使用异步 API）
    async def rerank_one(task: ChunkTask) -> None:
        """对单个 task 执行 rerank（异步）"""
        docs = task.retrieved_docs or []
        ranked = await rerank_async(task.query, docs, config)
        top_docs = ranked[:keep_k]
        task.context = "\n\n".join([f"【{res['source']}】{res['content']}" for res in top_docs])
        logger.debug(
            "[{}-{}] rerank 后最终使用 {} 条: {}",
            task.document_id,
            task.chunk_id,
            len(top_docs),
            [res.get("id") for res in top_docs],
        )

    if need_rerank_tasks:
        await asyncio.gather(*[rerank_one(task) for task in need_rerank_tasks])


async def batch_check_async(
    chunk_tasks: list[ChunkTask], checker: FlexibleChecker, config: Config
) -> list[dict[str, Any]]:
    """
    第四步：使用协程并发执行检查（异步 IO，适合高并发网络请求）

    Args:
        chunk_tasks: chunk 任务列表（必须已包含 context）
        checker: 检查器实例
        config: 配置对象

    Returns:
        审查结果列表
    """
    concurrency = config.api_concurrency
    logger.debug("步骤 4/4: 异步并发执行审查 (concurrency={})...", concurrency)

    semaphore = asyncio.Semaphore(concurrency)

    async def check_one(task: ChunkTask) -> dict:
        """检查单个 chunk，带信号量限制并发"""
        async with semaphore:
            result = await checker.check_async(
                document_id=task.document_id,
                chunk_id=task.chunk_id,
                chunk_content=task.content,
                context_text=task.context or "",
            )
            task.result = {
                "document_id": task.document_id,
                "chunk_id": task.chunk_id,
                "result": result,
            }
            return task.result

    # 并发执行所有检查
    results_list = await asyncio.gather(*[check_one(task) for task in chunk_tasks], return_exceptions=True)

    # 处理结果
    results: list[dict] = []
    for idx, result in enumerate(results_list):
        if isinstance(result, Exception):
            task = chunk_tasks[idx]
            logger.debug("[{}-{}] 处理失败: {}", task.document_id, task.chunk_id, result)
        elif result is not None:
            results.append(result)

    return results


def aggregate_results(results: list[dict], save_to_db: bool = True, db_repo: ViolationRepository | None = None) -> CheckResult | None:
    """
    汇总输出结果（仅保留有违规的结果，不显示分块信息）

    Args:
        results: 审查结果列表
        save_to_db: 是否保存到数据库
        db_repo: 数据库仓库实例

    Returns:
        CheckResult 对象，如果没有违规则返回 None
    """
    violations: list[Violation] = []
    summaries: list[str] = []

    for item in results:
        document_id = item.get("document_id")
        if not isinstance(document_id, str):
            continue

        result_json = item.get("result")
        if not isinstance(result_json, dict):
            continue

        current_violations = result_json.get("violations") or []
        if not isinstance(current_violations, list) or not current_violations:
            # 未发现违规的分块直接跳过
            continue

        # 收集摘要（用于整体 summary）
        summary_text = result_json.get("summary")
        if isinstance(summary_text, str) and summary_text.strip():
            summaries.append(summary_text.strip())

        # 将每条违规记录转换为 Violation 模型
        for v in current_violations:
            try:
                violation = Violation.model_validate(v)

                # 保存到数据库，用自增 ID 回填
                if save_to_db and db_repo is not None:
                    record = db_repo.insert(violation)
                    violation.violation_id = record.violation_id
                    logger.debug("违规项已保存到数据库: {}", record.violation_id)

                violations.append(violation)
            except Exception as e:
                # 个别字段不匹配时跳过该条
                logger.debug("跳过无效的违规项: {}", e)
                continue

    total_violations = len(violations)
    if total_violations == 0:
        logger.debug("汇总结果: 未发现任何违规。")
        return None

    overall_summary = "\n".join(summaries) if summaries else f"共发现 {total_violations} 处疑似违规。"

    check_result = CheckResult(
        document_id=document_id,
        summary=overall_summary,
        total_violations=total_violations,
        violations=violations,
    )

    logger.debug("汇总结果（CheckResult）：{}", check_result.model_dump_json(ensure_ascii=False, indent=2))
    return check_result


async def run_check_workflow_async(
    file_path: Path | str | None = None,
    document_id: str = "default",
    chunk_tasks: list[ChunkTask] | None = None,
    progress_callback: ProgressCallback | None = None,
    model_config: Any | None = None,
    text_content: str | None = None,
    save_to_db: bool = True,
    db_repo: ViolationRepository | None = None,
) -> tuple[CheckResult | None, float, list[ChunkTask] | None]:
    """
    执行文档审查工作流程（异步版本）

    Args:
        file_path: 待审查文档路径（与 text_content 二选一）
        document_id: 文档 ID
        chunk_tasks: 预先准备好的 chunk 任务（包含 embedding 和 context），用于复用模式
        progress_callback: 进度回调函数，签名为 (step_name, progress_ratio, message)
        model_config: 可选的模型配置，如果不传则使用默认模型
        text_content: 直接传入的文本内容（与 file_path 二选一）
        save_to_db: 是否将违规项保存到数据库
        db_repo: 数据库仓库实例，如果不传则创建默认实例

    Returns:
        (CheckResult 对象, 耗时秒数, chunk_tasks)，如果没有违规则 CheckResult 为 None
        返回 chunk_tasks 用于后续复用
    """

    def report_progress(step: str, ratio: float, msg: str) -> None:
        """内部进度上报"""
        if progress_callback:
            progress_callback(step, ratio, msg)
        logger.debug("[进度] {} - {} - {}", step, ratio, msg)

    start_time = time.time()

    load_dotenv()
    config = Config()

    # 初始化数据库仓库（如果需要保存到数据库且未提供）
    if save_to_db and db_repo is None:
        db_repo_for_use = ViolationRepository()
    else:
        db_repo_for_use = db_repo

    # 如果没有提供 chunk_tasks，则需要执行完整的流程
    if chunk_tasks is None:
        # ========== 准备阶段 ==========
        report_progress("准备", 0.05, "正在预加载资源...")
        warmup(config)

        # 创建 Retriever 实例（用于召回）
        retriever = Retriever(config)

        # ========== 文档切片 ==========
        report_progress("文档切片", 0.10, "正在解析文档...")

        # 支持直接传入文本内容或从文件读取
        if text_content is not None:
            doc_content = text_content
            logger.debug("使用直接传入的文本内容，长度: {}", len(doc_content))
        elif file_path is not None:
            doc_content = load_word(file_path)
            logger.debug("从文件读取内容: {}", file_path)
        else:
            raise ValueError("必须提供 file_path 或 text_content 参数之一")

        doc_content = preprocess_text(doc_content)
        logger.debug("预处理后文本长度: {}", len(doc_content))

        report_progress("文档切片", 0.15, "正在进行文本分块...")
        chunks = split_text(doc_content, mode=config.chunk_mode)
        logger.debug("chunk 数量: {}", len(chunks))
        for i, chunk in enumerate(chunks):
            logger.debug("[chunk-{}] {}", i, chunk)

        # 筛选需要处理的 chunks
        tasks = [(i, chunk) for i, chunk in enumerate(chunks)]

        if not tasks:
            logger.debug("没有需要处理的 chunks")
            elapsed_time = time.time() - start_time
            return None, elapsed_time, None

        report_progress("文档切片", 0.20, f"文档已切分为 {len(tasks)} 个片段")

        # 构造 chunk 任务模型列表
        chunk_tasks = [
            ChunkTask(document_id=document_id, chunk_id=str(i), content=chunk, query=chunk) for i, chunk in tasks
        ]

        # ========== 切片向量化 ==========
        report_progress("切片向量化", 0.25, f"正在生成 {len(chunk_tasks)} 个向量...")
        chunk_tasks = await generate_embeddings_async(chunk_tasks, config)
        if not chunk_tasks:
            elapsed_time = time.time() - start_time
            return None, elapsed_time, None
        report_progress("切片向量化", 0.40, f"向量化完成，共 {len(chunk_tasks)} 个")

        # ========== 检索知识库 ==========
        report_progress("检索知识库", 0.45, "正在检索相关案例和法规...")
        batch_retrieve(chunk_tasks, retriever, config)
        if not chunk_tasks:
            logger.debug("召回过滤后无剩余 chunk，跳过 rerank 与检查")
            elapsed_time = time.time() - start_time
            return None, elapsed_time, []
        report_progress("检索知识库", 0.55, f"检索完成，{len(chunk_tasks)} 个片段有相关内容")

        # ========== 重排序 ==========
        report_progress("重排序", 0.60, "正在对检索结果进行重排序...")
        await batch_rerank(chunk_tasks, config)
        report_progress("重排序", 0.70, "重排序完成")
    else:
        # 复用模式：使用提供的 chunk_tasks（已包含 embedding、retrieved_docs、context）
        report_progress("准备", 0.70, "使用缓存数据，跳过前置步骤")
        logger.debug("使用复用模式，跳过 embedding、召回与 rerank 步骤")

    # 创建 FlexibleChecker 实例
    if model_config is None:
        model_id = get_default_model_id()
        model_config = get_model_config(model_id)
    checker = FlexibleChecker(config, model_config)

    # ========== 思考 (LLM 审查) ==========
    report_progress("思考", 0.75, f"AI 正在分析 {len(chunk_tasks)} 个片段...")
    results = await batch_check_async(chunk_tasks, checker, config)
    report_progress("思考", 0.90, "AI 分析完成")

    # ========== 生成结论 ==========
    report_progress("生成结论", 0.95, "正在汇总审查结果...")
    check_result = aggregate_results(results, save_to_db=save_to_db, db_repo=db_repo_for_use)

    elapsed_time = time.time() - start_time
    report_progress("生成结论", 1.0, f"审查完成，耗时 {elapsed_time:.1f} 秒")
    return check_result, elapsed_time, chunk_tasks
