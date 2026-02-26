"""并行多轮测试模块，用于同时运行多个文档的多轮测试"""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from loguru import logger

from src.demo.core.config import Config
from src.demo.retrieval.retrieve import warmup
from src.demo.utils.stats import StatisticsResult
from tests.test_multi_round import run_multiple_tests


def run_parallel_multi_tests(
    files: list[str | Path],
    actual_violations_file: Path | str,
    config: Config,
    log_dir: Path | None = None,
    reuse_retrieval: bool = False,
    max_concurrent_files: int = 5,
) -> dict[str, list[StatisticsResult]]:
    """
    并行运行多个文件的多轮测试

    Args:
        files: 待测试的文件路径列表
        actual_violations_file: 实际违规文件路径
        config: 配置对象
        log_dir: 日志目录
        reuse_retrieval: 是否复用召回结果
        max_concurrent_files: 最大同时处理的文件数（建议不要太大，避免API限流）

    Returns:
        字典：{文件名: 统计结果列表}
    """
    if log_dir is None:
        log_dir = Config.log_dir

    # 配置统一日志
    logger.remove()
    logger.add(
        lambda msg: print(msg, end=""),
        format="{message}",
        level="INFO",
        colorize=False,
    )
    logger.add(
        log_dir / "demo_parallel.log",
        rotation="1 day",
        encoding="utf-8",
        format="{time:YYYY-MM-DD HH:mm:ss.SSS} | {level: <8} | {name}:{function}:{line} - {message}",
        level="DEBUG",
    )

    logger.info("=" * 80)
    logger.info("🚀 启动并行测试任务")
    logger.info("待测文件数: {}", len(files))
    logger.info("并行文件数: {}", max_concurrent_files)
    logger.info("单文件并发: {}", config.max_workers)
    logger.info("测试轮数: {}", config.test_rounds)
    logger.info("=" * 80 + "\n")

    # 预热：初始化全局资源，避免多线程竞争
    logger.info("🔥 正在预热资源...")
    warmup(config)
    logger.info("✅ 预热完成\n")

    results = {}

    with ThreadPoolExecutor(max_workers=max_concurrent_files) as executor:
        futures = {}
        for file_path in files:
            path_obj = Path(file_path)
            doc_id = path_obj.stem

            # 提交任务
            future = executor.submit(
                run_multiple_tests,
                file_path=path_obj,
                document_id=doc_id,
                actual_violations_file=actual_violations_file,
                config=config,
                log_dir=log_dir,
                reuse_retrieval=reuse_retrieval,
                is_parallel=True,  # 标记为并行模式
            )
            futures[future] = doc_id

        # 等待所有任务完成
        for future in futures:
            doc_id = futures[future]
            try:
                file_stats = future.result()
                results[doc_id] = file_stats
                logger.info("✅ 文件 [{}] 测试完成", doc_id)
            except Exception as e:
                logger.error("❌ 文件 [{}] 测试失败: {}", doc_id, e)
                results[doc_id] = []

    # 所有完成后，打印总汇
    logger.info("\n" + "=" * 80)
    logger.info("📊 并行测试总结果")
    logger.info("=" * 80 + "\n")

    for doc_id, stats in results.items():
        if stats:
            avg_acc = sum(s.accuracy for s in stats) / len(stats)
            avg_fp = sum(s.false_positive_rate for s in stats) / len(stats)
            logger.info("[{}] 平均准确率: {:.1%}, 平均误判率: {:.1%}", doc_id, avg_acc, avg_fp)
        else:
            logger.info("[{}] 无有效统计结果", doc_id)

    return results


if __name__ == "__main__":
    config = Config()

    actual_violations_file = config.actual_violations_file
    reuse_retrieval = False

    if not actual_violations_file.exists():
        logger.error(f"实际违规文件不存在: {actual_violations_file}")
        exit(1)

    # 指定要测试的文件列表
    test_files = ["test_docs/test_001.docx", "test_docs/test_002.docx", "test_docs/test_003.docx"]

    # 过滤存在的文件
    valid_files = [f for f in test_files if Path(f).exists()]

    if valid_files:
        run_parallel_multi_tests(
            files=valid_files,
            actual_violations_file=actual_violations_file,
            config=config,
            reuse_retrieval=reuse_retrieval,
            max_concurrent_files=5,  # 同时处理的文件数
        )
    else:
        logger.warning("未找到有效的测试文件")
