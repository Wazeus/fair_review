"""结果统计模块，用于统计 checker 的准确率和误判率"""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from loguru import logger

from ..core.models import CheckResult


def _longest_common_subsequence(s1: str, s2: str) -> int:
    """
    计算两个字符串的最长公共连续子串长度

    Args:
        s1: 字符串1
        s2: 字符串2

    Returns:
        最长公共连续子串的长度
    """
    s1_normalized = s1.strip().lower()
    s2_normalized = s2.strip().lower()

    # 去除末尾标点
    def strip_trailing_punctuation(text: str) -> str:
        while text and text[-1] in "。，；！？,.!?;：:":
            text = text[:-1]
        return text.strip()

    s1_stripped = strip_trailing_punctuation(s1_normalized)
    s2_stripped = strip_trailing_punctuation(s2_normalized)

    max_match = 0
    for i in range(len(s1_stripped)):
        for j in range(len(s2_stripped)):
            match_len = 0
            while (
                i + match_len < len(s1_stripped)
                and j + match_len < len(s2_stripped)
                and s1_stripped[i + match_len] == s2_stripped[j + match_len]
            ):
                match_len += 1
            max_match = max(max_match, match_len)

    return max_match


@dataclass
class StatisticsResult:
    """统计结果数据模型"""

    total_actual_violations: int  # 实际违规数量
    total_detected_violations: int  # 判定违规数量（检测到的总数 = 命中 + 误判）
    hit_count: int  # 命中数量
    false_positive_count: int  # 误判数量（检查出但实际没有的）
    accuracy: float  # 准确率 = 命中数量 / 实际违规数量
    false_positive_rate: float  # 误判率 = 误判数量 / 实际违规数量
    elapsed_time: float  # 花费时间（秒）
    check_result: dict[str, Any] | None = None  # 详细审查结果 (序列化后的字典)


def load_actual_violations(file_path: Path | str, document_id: str | None = None) -> list[str]:
    """
    加载实际违规列表

    新格式: list[str] - 每个违规点一个字符串
    旧格式: list[list[str]] - 兼容处理
    """
    with open(file_path, encoding="utf-8") as f:
        data = json.load(f)

    if not isinstance(data, list):
        raise ValueError(f"actual_violations.json 必须是数组格式，当前格式: {type(data)}")

    violations = []

    for item in data:
        # 如果指定了 document_id，只加载匹配的文档
        if document_id and item.get("document_id") != document_id:
            continue

        # 优先读取新格式的 "violations" 字段
        item_violations = item.get("violations", [])
        if item_violations:
            # 新格式: list[str]
            if isinstance(item_violations[0] if item_violations else "", str):
                violations.extend(item_violations)
            elif isinstance(item_violations[0] if item_violations else "", list):
                # 旧格式 list[list[str]]，合并每组
                for group in item_violations:
                    if isinstance(group, list):
                        violations.append(" ".join(str(v) for v in group))
                    else:
                        violations.append(str(group))
        else:
            # 兼容旧的 "violation_keyword_list" 字段
            old_list = item.get("violation_keyword_list", [])
            if old_list:
                if isinstance(old_list[0], list):
                    # list[list[str]] 格式，合并每组
                    for group in old_list:
                        violations.append(" ".join(str(v) for v in group) if isinstance(group, list) else str(group))
                elif isinstance(old_list[0], str):
                    # list[str] 格式
                    violations.extend(old_list)

    return violations


def calculate_statistics(
    check_result: CheckResult | dict[str, Any],
    actual_violations_file: Path | str,
    elapsed_time: float,
    document_id: str | None = None,
) -> StatisticsResult:
    """
    计算统计结果
    """
    # 加载实际违规列表
    actual_violations = load_actual_violations(actual_violations_file, document_id=document_id)
    total_actual = len(actual_violations)

    # 解析检查结果
    if isinstance(check_result, CheckResult):
        violations = check_result.violations
    else:
        violations = check_result.get("violations", [])

    # 提取检查结果中的 original_content
    detected_contents: list[str] = []
    for violation in violations:
        if isinstance(violation, dict):
            violation_details = violation.get("violation_details", {})
        else:
            if hasattr(violation, "violation_details"):
                violation_details = violation.violation_details.model_dump()
            else:
                violation_details = {}

        original_content = violation_details.get("original_content", "")
        if original_content:
            detected_contents.append(original_content.strip())

    # 计算命中数量：每个检测结果找到最佳匹配的基准（允许一个基准匹配多次）
    matched_detected_count = 0
    false_positive_count = 0

    for detected_content in detected_contents:
        best_match_score = 0
        # 找到与该检测结果最相似的基准
        for actual_violation in actual_violations:
            score = _longest_common_subsequence(detected_content, actual_violation)
            if score > best_match_score:
                best_match_score = score
        # 至少6个连续字符相同才算匹配成功
        if best_match_score >= 6:
            matched_detected_count += 1
        else:
            false_positive_count += 1

    # 命中数 = 成功匹配的检测结果数量（允许一个基准被多次匹配）
    hit_count = matched_detected_count

    # 计算判定违规总数
    total_detected = len(detected_contents)

    # 计算准确率: 命中数 / 基准数（可能超过100%表示重复检测）
    accuracy = hit_count / total_actual if total_actual > 0 else 0.0

    # 计算误判率: 误判数 / 基准数
    false_positive_rate = false_positive_count / total_actual if total_actual > 0 else 0.0

    # 序列化 CheckResult
    if isinstance(check_result, CheckResult):
        check_result_dict = check_result.model_dump()
    elif isinstance(check_result, dict):
        check_result_dict = check_result
    else:
        check_result_dict = {}

    return StatisticsResult(
        total_actual_violations=total_actual,
        total_detected_violations=total_detected,
        hit_count=hit_count,
        false_positive_count=false_positive_count,
        accuracy=accuracy,
        false_positive_rate=false_positive_rate,
        elapsed_time=elapsed_time,
        check_result=check_result_dict,
    )


def calculate_consistency(results: list[StatisticsResult]) -> float:
    """
    计算多轮测试结果的一致性（稳定性）指标

    一致性 = 1 - (max(accuracy) - min(accuracy))
    值越大表示结果越稳定

    Args:
        results: 多轮测试的统计结果列表

    Returns:
        一致性指标
    """
    if not results:
        return 0.0

    accuracies = [r.accuracy for r in results]
    return 1.0 - (max(accuracies) - min(accuracies))


def print_statistics(stats: StatisticsResult) -> None:
    """
    使用 logger.info 打印统计结果

    Args:
        stats: 统计结果
    """
    logger.info("=" * 60)
    logger.info("📊 统计结果")
    logger.info("=" * 60 + "")
    logger.info("实际违规数量: {}", stats.total_actual_violations)
    logger.info("命中数量: {}", stats.hit_count)
    logger.info("误判数量: {}", stats.false_positive_count)
    logger.info(
        "准确率: {:.2%} ({}/{})",
        stats.accuracy,
        stats.hit_count,
        stats.total_actual_violations,
    )
    logger.info(
        "误判率: {:.2%} ({}/{})",
        stats.false_positive_rate,
        stats.false_positive_count,
        stats.total_actual_violations,
    )
    logger.info("花费时间: {:.2f} 秒", stats.elapsed_time)
    logger.info("=" * 60)
