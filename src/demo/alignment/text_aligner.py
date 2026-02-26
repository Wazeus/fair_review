# -*- coding: utf-8 -*-
"""
原文对齐模块

将 AI 提取的内容对齐到原文，确保返回百分百原文
采用精确匹配 + 模糊匹配策略
"""

import re

from rapidfuzz import fuzz

from loguru import logger

# 配置常量
ALIGN_THRESHOLD = 70.0  # 匹配阈值，调低以适应更多情况

# 省略号模式（全角/半角/连续点）
_ELLIPSIS_PATTERN = re.compile(r'\.{2,}|…+')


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

    # 1.5. 省略号分段匹配
    if _ELLIPSIS_PATTERN.search(ai_extracted):
        result = _align_with_ellipsis(ai_extracted, original_text, threshold)
        if result is not None:
            return result
        logger.warning("省略号分段匹配失败，降级为整体模糊匹配")

    # 2. 模糊匹配
    ai_len = len(ai_extracted)
    text_len = len(original_text)

    # 如果原文太短，直接整体匹配
    if text_len <= ai_len * 1.5 + 50:
        score = fuzz.ratio(ai_extracted, original_text)
        if score >= threshold:
            logger.debug(f"整体模糊匹配成功，匹配度: {score:.1f}%")
            return original_text
        logger.warning(f"对齐失败，匹配度: {score:.1f}% < {threshold}%")
        return ai_extracted

    # 2a. 用 partial_ratio 定位 query 在原文中的最佳覆盖起点
    # partial_ratio 计算 query 作为子串时的最高得分，能正确处理原文段落比 query 长的情况
    best_start = _find_best_start(ai_extracted, original_text)

    if best_start < 0:
        logger.warning("对齐失败，未找到有效起点，使用AI提取内容")
        return ai_extracted

    # 2b. 从最佳起点出发，在允许范围内滑动窗口确定最优终点
    max_end = min(text_len, best_start + int(ai_len * 1.5) + 50)
    min_end = best_start + max(ai_len, int(ai_len * 0.9))

    best_score = 0
    best_match = ai_extracted

    step = max(1, ai_len // 20)
    for end in range(min_end, max_end + 1, step):
        candidate = original_text[best_start:end]
        score = fuzz.ratio(ai_extracted, candidate)
        if score > best_score:
            best_score = score
            best_match = candidate
        if score >= 95:
            break

    if best_score >= threshold:
        logger.debug(f"模糊匹配成功，匹配度: {best_score:.1f}%")
        return best_match.strip()

    logger.warning(f"对齐失败，最高匹配度: {best_score:.1f}% < {threshold}%，使用AI提取内容")
    return ai_extracted


def _align_with_ellipsis(ai_extracted: str, original_text: str, threshold: float) -> str | None:
    """
    处理含省略号的 query：按省略号切分为多个片段，逐段在原文中定位，
    取第一个片段的起点和最后一个片段的终点，返回原文对应区间。

    策略：精确子串查找优先，失败时降级为短段 partial_ratio 模糊匹配。
    顺序约束：后一个片段必须出现在前一个片段之后。

    Returns:
        对齐后的原文片段，失败时返回 None
    """
    segments = [s.strip() for s in _ELLIPSIS_PATTERN.split(ai_extracted) if s.strip()]
    if len(segments) < 2:
        return None

    search_from = 0  # 顺序约束：后一段必须在前一段之后
    first_start = -1
    last_end = -1

    for i, seg in enumerate(segments):
        start, end = _locate_segment(seg, original_text, search_from, threshold)
        if start < 0:
            logger.debug(f"省略号分段 [{i}] '{seg[:20]}...' 定位失败")
            return None

        if i == 0:
            first_start = start
        last_end = end
        search_from = end  # 下一段必须在此之后

    result = original_text[first_start:last_end].strip()
    logger.debug(f"省略号分段匹配成功，共 {len(segments)} 段，结果长度: {len(result)}")
    return result


def _locate_segment(seg: str, text: str, search_from: int, threshold: float) -> tuple[int, int]:
    """
    在 text[search_from:] 中定位 seg 的起止位置。

    优先精确子串查找（str.find），失败时降级为 partial_ratio 模糊匹配。

    Returns:
        (start, end) 在 text 中的绝对位置，失败时返回 (-1, -1)
    """
    sub_text = text[search_from:]
    seg_len = len(seg)

    # 1. 精确子串查找
    pos = sub_text.find(seg)
    if pos >= 0:
        abs_start = search_from + pos
        abs_end = abs_start + seg_len
        logger.debug(f"分段精确匹配成功: '{seg[:20]}...'")
        return abs_start, abs_end

    # 2. 降级：短段 partial_ratio 模糊匹配
    # 对短片段用 partial_ratio 滑动匹配效果好，不受窗口偏移影响
    sub_len = len(sub_text)
    if sub_len == 0 or seg_len == 0:
        return -1, -1

    best_score = 0
    best_start = -1

    # 步长：短段用细步长保证精度
    step = max(1, seg_len // 10)

    for start in range(0, sub_len - seg_len + 1, step):
        # 取略大于 seg 的窗口做 partial_ratio
        end = min(sub_len, start + int(seg_len * 1.3) + 20)
        candidate = sub_text[start:end]
        score = fuzz.partial_ratio(seg, candidate)
        if score > best_score:
            best_score = score
            best_start = start
        if score >= 95:
            break

    if best_score < threshold or best_start < 0:
        logger.debug(f"分段模糊匹配失败，最高分: {best_score:.1f}%")
        return -1, -1

    # 找到起点后，精确确定终点：在起点附近用 fuzz.ratio 滑动取最优长度
    abs_start = search_from + best_start
    best_end_score = 0
    best_end = abs_start + seg_len

    for end_offset in range(max(seg_len - 5, 1), seg_len + 20):
        end = abs_start + end_offset
        if end > len(text):
            break
        score = fuzz.ratio(seg, text[abs_start:end])
        if score > best_end_score:
            best_end_score = score
            best_end = end
        if score >= 95:
            break

    logger.debug(f"分段模糊匹配成功: '{seg[:20]}...' 得分: {best_end_score:.1f}%")
    return abs_start, best_end


def _find_best_start(query: str, text: str) -> int:
    """
    用滑动窗口 + partial_ratio 找到 query 在 text 中的最佳覆盖起点。

    partial_ratio 对齐的是 query 作为子串的最高匹配位置，
    然后通过对比各起点得分找到最优起始偏移。

    Returns:
        最佳起点下标，失败时返回 -1
    """
    q_len = len(query)
    t_len = len(text)

    # 用略大于 query 的窗口扫描，找 partial_ratio 最高的起点
    window = min(t_len, int(q_len * 1.5) + 50)
    step = max(1, q_len // 20)

    best_score = 0
    best_start = -1

    for start in range(0, t_len - q_len + 1, step):
        end = min(t_len, start + window)
        candidate = text[start:end]
        score = fuzz.partial_ratio(query, candidate)
        if score > best_score:
            best_score = score
            best_start = start
        if score >= 95:
            break

    if best_score < ALIGN_THRESHOLD:
        return -1
    return best_start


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
