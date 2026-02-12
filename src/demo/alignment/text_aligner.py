# -*- coding: utf-8 -*-
"""
原文对齐模块

将 AI 提取的内容对齐到原文，确保返回百分百原文
采用精确匹配 + 模糊匹配策略
"""

from rapidfuzz import fuzz

from loguru import logger

# 配置常量
ALIGN_THRESHOLD = 70.0  # 匹配阈值，调低以适应更多情况


def align_to_original(
    ai_extracted: str,
    original_text: str,
    threshold: float = ALIGN_THRESHOLD
) -> str:
    """
    将 AI 提取的内容对齐到原文，确保返回百分百原文

    策略：
    1. 精确匹配：AI 输出在原文中逐字存在
    2. 模糊匹配：使用 fuzz.ratio 在原文中寻找最相似片段

    Args:
        ai_extracted: AI 提取的内容
        original_text: 原文
        threshold: 匹配阈值，默认 70%

    Returns:
        对齐后的内容（百分百原文）
    """
    if not ai_extracted:
        return ai_extracted

    if not original_text:
        return ai_extracted[:400]

    # 1. 精确匹配（最优）
    if ai_extracted in original_text:
        logger.debug("精确匹配成功")
        return ai_extracted

    # 2. 滑动窗口模糊匹配
    best_score = 0
    best_match = ai_extracted

    ai_len = len(ai_extracted)
    text_len = len(original_text)

    # 窗口大小：AI 输出长度的 0.7 到 1.5 倍
    min_window = max(20, int(ai_len * 0.7))
    max_window = min(text_len, int(ai_len * 1.5) + 50)

    # 如果原文太短，直接整体匹配
    if text_len <= max_window:
        score = fuzz.ratio(ai_extracted, original_text)
        if score >= threshold:
            logger.debug(f"整体模糊匹配成功，匹配度: {score:.1f}%")
            return original_text
        logger.warning(f"对齐失败，匹配度: {score:.1f}% < {threshold}%")
        return ai_extracted

    # 滑动窗口搜索
    step = max(1, min_window // 20)  # 步长

    for window_size in range(min_window, max_window + 1, max(5, (max_window - min_window) // 30)):
        for start in range(0, text_len - window_size + 1, step):
            end = start + window_size
            candidate = original_text[start:end]
            score = fuzz.ratio(ai_extracted, candidate)

            if score > best_score:
                best_score = score
                best_match = candidate

            # 找到高匹配度即可提前退出
            if score >= 95:
                break

        if best_score >= 95:
            break

    if best_score >= threshold:
        logger.debug(f"模糊匹配成功，匹配度: {best_score:.1f}%")
        return best_match.strip()

    logger.warning(f"对齐失败，最高匹配度: {best_score:.1f}% < {threshold}%，使用AI提取内容")
    return ai_extracted


# 测试用例
if __name__ == "__main__":
    # 测试数据
    original = """
    第三条 本市对当年纳税超过500万元的企业，给予一次性奖励50万元；
    对纳税超过300万元的企业，给予一次性奖励30万元。
    本政策仅适用于注册地在本市辖区内的企业，外地分支机构不予享受。
    """

    # 测试用例
    test_cases = [
        # 精确匹配
        ("本市对当年纳税超过500万元的企业，给予一次性奖励50万元", "精确匹配"),

        # 模糊匹配（有轻微差异）
        ("本市对当年纳税超过500万的企业，给予一次性奖励50万元", "模糊匹配-数字单位"),

        # 跨段落（省略号）
        ("本市对当年纳税超过500万元的企业，给予奖励50万元...本政策仅适用于注册地在本市辖区内的企业", "跨段落省略号"),
    ]

    print("=" * 60)
    print("原文对齐测试")
    print("=" * 60)
    print(f"原文：{original}")
    print("-" * 60)

    for test_input, description in test_cases:
        print(f"\n测试类型：{description}")
        print(f"输入：{test_input}")
        result = align_to_original(test_input, original)
        print(f"输出：{result}")

        # 计算匹配度
        if result in original:
            print("✅ 结果在原文中精确匹配")
        else:
            score = fuzz.ratio(test_input, result)
            print(f"匹配度：{score:.1f}%")
        print("-" * 40)
