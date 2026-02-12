import asyncio
from pathlib import Path

from loguru import logger

from .config import Config
from .models import CheckResult
from ..utils.stats import calculate_statistics, print_statistics
from .workflow import run_check_workflow_async

# 初始化配置实例（Config 内部会自动加载环境变量）
_config = Config()

# 配置日志输出到文件
LOG_DIR = _config.log_dir
LOG_DIR.mkdir(parents=True, exist_ok=True)

# 移除默认的控制台输出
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
    LOG_DIR / "demo.log",
    rotation="1 day",
    encoding="utf-8",
    format="{time:YYYY-MM-DD HH:mm:ss.SSS} | {level: <8} | {name}:{function}:{line} - {message}",
    level="DEBUG",
)


def main(
    file_path: Path | str,
    document_id: str,
    actual_violations_file: Path | str | None = None,
    config: Config | None = None,
) -> CheckResult | None:
    """
    主函数：执行文档审查流程

    Args:
        file_path: 待审查文档路径
        document_id: 文档 ID
        actual_violations_file: 实际违规的 JSON 文件路径（用于统计准确率，如果为 None 则使用 config 中的配置）
        config: 配置对象（如果为 None 则从环境变量加载）

    Returns:
        CheckResult 对象，如果没有违规则返回 None
    """
    if config is None:
        config = Config()

    # 如果没有提供 actual_violations_file，则使用 config 中的配置
    if actual_violations_file is None:
        actual_violations_file = config.actual_violations_file

    # 调用工作流执行审查
    check_result, elapsed_time, _ = asyncio.run(
        run_check_workflow_async(
            file_path=file_path,
            document_id=document_id,
        )
    )

    # 统计准确率和误判率（如果提供了实际违规文件）
    if actual_violations_file and Path(actual_violations_file).exists():
        if check_result:
            stats = calculate_statistics(check_result, actual_violations_file, elapsed_time, document_id=document_id)
            print_statistics(stats)
        else:
            # 未发现违规时也计算统计（命中率为0）
            from demo.stats import StatisticsResult, load_actual_violations

            actual_violations = load_actual_violations(actual_violations_file, document_id=document_id)
            stats = StatisticsResult(
                total_actual_violations=len(actual_violations),
                total_detected_violations=0,
                hit_count=0,
                false_positive_count=0,
                accuracy=0.0,
                false_positive_rate=0.0,
                elapsed_time=elapsed_time,
            )
            print_statistics(stats)
    else:
        # 无实际违规文件时，输出基本统计
        logger.info("\n" + "=" * 60)
        logger.info("📊 本次审查统计")
        logger.info("=" * 60)
        logger.info("  文档 ID: {}", document_id)
        logger.info("  耗时: {:.2f} 秒", elapsed_time)
        if check_result:
            logger.info("  发现违规数: {}", check_result.total_violations)
        else:
            logger.info("  发现违规数: 0")
        logger.info("=" * 60 + "\n")

    return check_result


def cli() -> None:
    """命令行接口"""
    import argparse

    parser = argparse.ArgumentParser(
        description="公平竞争审查系统 - 政策文档审查工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
# 单次测试
python -m demo.main -f default_docs/合川区促进工业投资放量若干政策措施.docx
""",
    )

    parser.add_argument(
        "--file-path",
        "-f",
        type=str,
        required=True,
        help="待审查的文档路径（支持 .docx 格式）",
    )

    parser.add_argument(
        "--document-id",
        type=str,
        default=None,
        help="文档 ID（默认从文件名生成）",
    )

    parser.add_argument(
        "--actual-violations",
        type=str,
        default=None,
        help="实际违规的 JSON 文件路径（用于统计准确率）",
    )

    parser.add_argument(
        "--multi-test",
        action="store_true",
        help="启用多轮测试模式",
    )

    parser.add_argument(
        "--rounds",
        type=int,
        default=10,
        help="多轮测试的轮数（默认: 10）",
    )

    parser.add_argument(
        "--reuse-retrieval",
        action="store_true",
        help="多轮测试时复用向量召回结果（只计算一次 embedding 和召回）",
    )

    args = parser.parse_args()

    # 解析文件路径
    file_path = Path(args.file_path)
    if not file_path.exists():
        logger.error("文件不存在: {}", file_path)
        return

    # 生成文档 ID
    document_id = args.document_id or file_path.stem

    # 加载配置（Config 内部会自动加载环境变量）
    config = Config()

    # 解析实际违规文件路径（如果命令行提供了则优先使用，否则使用 config 中的配置）
    actual_violations_file = Path(args.actual_violations) if args.actual_violations else config.actual_violations_file

    # 单次测试模式（默认）
    logger.info("开始审查文档: {}\n", file_path)
    result = main(
        file_path=file_path,
        document_id=document_id,
        actual_violations_file=actual_violations_file,
        config=config,
    )

    if result:
        logger.info("\n✅ 审查完成！发现 {} 处违规\n", result.total_violations)
    else:
        logger.info("\n✅ 审查完成！未发现违规\n")


if __name__ == "__main__":
    cli()
