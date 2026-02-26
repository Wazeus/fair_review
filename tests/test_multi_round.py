"""多轮测试模块，用于批量运行多轮测试并输出统计结果"""

import asyncio
from pathlib import Path

from loguru import logger

from src.demo.core.config import Config
from src.demo.utils.stats import StatisticsResult, calculate_statistics, load_actual_violations
from src.demo.core.workflow import run_check_workflow_async


def run_multiple_tests(
    file_path: Path | str,
    document_id: str,
    actual_violations_file: Path | str,
    config: Config,
    log_dir: Path | None = None,
    reuse_retrieval: bool = False,
    is_parallel: bool = False,
) -> list[StatisticsResult]:
    """
    运行多轮测试并返回所有轮次的统计结果（只显示 INFO 级别日志）

    Args:
        file_path: 待审查文档路径
        document_id: 文档 ID
        actual_violations_file: 实际违规的 JSON 文件路径
        config: 配置对象（包含轮数和并发数）
        log_dir: 日志目录，默认使用配置中的 log_dir（output/logs）
        reuse_retrieval: 是否复用向量召回结果（True=复用，False=每轮独立）
        is_parallel: 是否处于并行多文件模式（如果是，则不初始化日志，避免重复）

    Returns:
        统计结果列表
    """
    num_rounds = config.test_rounds

    if log_dir is None:
        log_dir = config.log_dir

    # 如果不是并行模式，则配置日志
    if not is_parallel:
        # 临时禁用 DEBUG 日志：移除所有现有处理器，添加只显示 INFO 及以上级别的处理器
        logger.remove()

        # 控制台：只显示 INFO 级别的消息内容，不带前缀
        logger.add(
            lambda msg: print(msg, end=""),
            format="{message}",
            level="INFO",
            colorize=False,
        )

        # 文件：保留完整的日志格式，记录所有级别
        logger.add(
            log_dir / "demo.log",
            rotation="1 day",
            encoding="utf-8",
            format="{time:YYYY-MM-DD HH:mm:ss.SSS} | {level: <8} | {name}:{function}:{line} - {message}",
            level="DEBUG",
        )

    logger.info("=" * 80)
    logger.info(
        "🚀 [{}] 开始 {} 轮测试 ({})",
        document_id,
        num_rounds,
        "复用召回结果" if reuse_retrieval else "独立召回",
    )
    logger.info("=" * 80)

    all_stats: list[StatisticsResult] = []
    shared_chunk_tasks = None  # 用于复用模式的 chunk_tasks

    # 辅助函数：执行单轮测试
    def execute_single_round(r_num: int, input_tasks: list | None) -> tuple[int, StatisticsResult]:
        if not is_parallel:
            logger.info("\n" + "=" * 80)
            logger.info("📍 [{}] 第 {}/{} 轮测试", document_id, r_num, num_rounds)
            logger.info("=" * 80)
        else:
            logger.info("📍 [{}] 第 {}/{} 轮测试...", document_id, r_num, num_rounds)

        # 运行单次测试（异步版本）
        res, time_cost, _ = asyncio.run(
            run_check_workflow_async(
                file_path=file_path,
                document_id=f"{document_id}_round_{r_num}",
                chunk_tasks=input_tasks,
            )
        )

        # 计算统计
        if res:
            s = calculate_statistics(res, actual_violations_file, time_cost, document_id=document_id)
            logger.info(
                "[{}] 第 {} 轮完成 - 准确率: {:.1%}, 误判率: {:.1%}, 耗时: {:.2f}秒\n",
                document_id,
                r_num,
                s.accuracy,
                s.false_positive_rate,
                time_cost,
            )
            return r_num, s
        else:
            # 未发现违规
            actual_v = load_actual_violations(actual_violations_file, document_id=document_id)
            total_act = len(actual_v)
            empty_s = StatisticsResult(
                total_actual_violations=total_act,
                total_detected_violations=0,
                hit_count=0,
                false_positive_count=0,
                accuracy=0.0,
                false_positive_rate=0.0,
                elapsed_time=time_cost,
            )
            logger.info("[{}] 第 {} 轮完成 - 未发现违规, 耗时: {:.2f}秒\n", document_id, r_num, time_cost)
            return r_num, empty_s

    # 结果容器 (round_num, stats)
    results_with_round: list[tuple[int, StatisticsResult]] = []

    # 如果是复用模式，第一轮单独运行以获取 chunk_tasks
    start_round = 1
    if reuse_retrieval:
        logger.info("[{}] 复用模式：第一轮将执行完整的 embedding 和召回，后续轮次复用结果\n", document_id)

        # 运行第一轮
        if not is_parallel:
            logger.info("\n" + "=" * 80)
            logger.info("📍 [{}] 第 1/{} 轮测试 (初始化复用)", document_id, num_rounds)
            logger.info("=" * 80)

        check_result_1, elapsed_time_1, chunk_tasks_1 = asyncio.run(
            run_check_workflow_async(
                file_path=file_path,
                document_id=f"{document_id}_round_1",
                chunk_tasks=None,
            )
        )

        # 保存 chunk_tasks
        if chunk_tasks_1:
            shared_chunk_tasks = chunk_tasks_1
            logger.debug("[{}] 已保存第一轮的 embedding 和召回结果，后续轮次将复用", document_id)

        # 统计第一轮
        if check_result_1:
            stats_1 = calculate_statistics(
                check_result_1, actual_violations_file, elapsed_time_1, document_id=document_id
            )
        else:
            actual_violations = load_actual_violations(actual_violations_file, document_id=document_id)
            stats_1 = StatisticsResult(len(actual_violations), 0, 0, 0, 0.0, 0.0, elapsed_time_1)

        logger.info(
            "[{}] 第 1 轮完成 (Base) - 准确率: {:.1%}, 耗时: {:.2f}秒\n", document_id, stats_1.accuracy, elapsed_time_1
        )
        results_with_round.append((1, stats_1))
        start_round = 2

    # 并行运行剩余轮次
    from concurrent.futures import ThreadPoolExecutor, as_completed

    rounds_to_run = list(range(start_round, num_rounds + 1))
    if rounds_to_run:
        # 并发数：取 5 和 剩余轮数 的较小值，避免并发过高
        parallel_workers = min(len(rounds_to_run), 5)
        logger.info(f"🚀 启动线程池进行后续测试，并发数: {parallel_workers}")

        with ThreadPoolExecutor(max_workers=parallel_workers) as executor:
            # 提交任务
            future_to_round = {
                executor.submit(execute_single_round, r, shared_chunk_tasks if reuse_retrieval else None): r
                for r in rounds_to_run
            }

            for future in as_completed(future_to_round):
                r = future_to_round[future]
                try:
                    r_res, stats_res = future.result()
                    results_with_round.append((r_res, stats_res))
                except Exception as exc:
                    logger.error(f"第 {r} 轮测试产生异常: {exc}")

    # 按轮次排序并提取 StatisticsResult
    results_with_round.sort(key=lambda x: x[0])
    all_stats = [s for _, s in results_with_round]

    # 只有非并行模式才打印汇总表格，避免输出混乱
    if not is_parallel:
        # 输出汇总表格
        logger.info("\n" + "=" * 80 + "\n")
        logger.info("📊 [{}] 测试结果汇总表格\n", document_id)
        logger.info("=" * 80 + "\n")
        print_summary_table(all_stats)

        # 恢复原始日志配置（DEBUG 级别）
        logger.remove()

        # 控制台：只显示消息内容，不带前缀
        logger.add(
            lambda msg: print(msg, end=""),
            format="{message}",
            level="DEBUG",
            colorize=False,
        )

        # 文件：保留完整的日志格式
        logger.add(
            log_dir / "demo.log",
            rotation="1 day",
            encoding="utf-8",
            format="{time:YYYY-MM-DD HH:mm:ss.SSS} | {level: <8} | {name}:{function}:{line} - {message}",
            level="DEBUG",
        )

    return all_stats


def print_summary_table(all_stats: list[StatisticsResult]) -> None:
    """
    打印测试结果汇总表格

    Args:
        all_stats: 所有轮次的统计结果列表
    """
    if not all_stats:
        logger.info("没有可用的统计结果")
        return

    # 表头
    logger.info("┌────────┬──────────┬──────────┬──────────┬──────────┬──────────┬──────────┬────────────┐")
    logger.info("│  轮次  │ 实际违规 │ 判定违规 │  命中数  │  误判数  │  准确率  │  误判率  │  耗时(秒)  │")
    logger.info("├────────┼──────────┼──────────┼──────────┼──────────┼──────────┼──────────┼────────────┤")

    # 数据行
    for idx, stats in enumerate(all_stats, 1):
        logger.info(
            "│ {:^6} │  {:^6}  │  {:^6}  │  {:^6}  │  {:^6}  │  {:^6.1%}  │  {:^6.1%}  │  {:>8.2f}  │",
            idx,
            stats.total_actual_violations,
            stats.total_detected_violations,
            stats.hit_count,
            stats.false_positive_count,
            stats.accuracy,
            stats.false_positive_rate,
            stats.elapsed_time,
        )

    logger.info("└────────┴──────────┴──────────┴──────────┴──────────┴──────────┴──────────┴────────────┘")

    # 计算统计摘要
    if all_stats:
        avg_accuracy = sum(s.accuracy for s in all_stats) / len(all_stats)
        avg_false_positive_rate = sum(s.false_positive_rate for s in all_stats) / len(all_stats)
        avg_time = sum(s.elapsed_time for s in all_stats) / len(all_stats)
        total_time = sum(s.elapsed_time for s in all_stats)
        total_detected = sum(s.total_detected_violations for s in all_stats)
        total_hits = sum(s.hit_count for s in all_stats)
        total_false_positives = sum(s.false_positive_count for s in all_stats)

        logger.info("\n")
        logger.info("📈 统计摘要:")
        logger.info("  平均准确率: {:.2%}", avg_accuracy)
        logger.info("  平均误判率: {:.2%}", avg_false_positive_rate)
        logger.info("  平均耗时: {:.2f} 秒", avg_time)
        logger.info("  总耗时: {:.2f} 秒", total_time)
        logger.info("  总判定违规数: {}", total_detected)
        logger.info("  总命中数: {}", total_hits)
        logger.info("  总误判数: {}", total_false_positives)
        logger.info("=" * 80)


if __name__ == "__main__":
    config = Config()

    actual_violations_file = config.actual_violations_file
    reuse_retrieval = False

    if not actual_violations_file.exists():
        logger.error(f"实际违规文件不存在: {actual_violations_file}")
        exit(1)

    # --- 默认运行单个文件 ---
    default_file = "default_docs/合川区促进工业投资放量若干政策措施.docx"
    file_path = Path(default_file)
    document_id = "合川区促进工业投资放量若干政策措施"

    if not file_path.exists():
        logger.error(f"文件不存在: {file_path}")
        exit(1)

    run_multiple_tests(
        file_path=file_path,
        document_id=document_id,
        actual_violations_file=actual_violations_file,
        config=config,
        reuse_retrieval=reuse_retrieval,
    )
