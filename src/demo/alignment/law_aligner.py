# -*- coding: utf-8 -*-
"""
法律字段对齐模块

使用 Jaccard 相似度将 LLM 输出的法律字段对齐到标准法律条款
"""

import re
from loguru import logger
from .law_mapping import IMPLEMENTATION_TO_REGULATION_MAP


def jaccard_similarity(str1: str, str2: str) -> float:
    """
    计算两个字符串的 Jaccard 相似度
    
    Args:
        str1: 第一个字符串
        str2: 第二个字符串
    
    Returns:
        Jaccard 相似度分数 (0-1之间)
    """
    # 将字符串转换为字符集合
    set1 = set(str1)
    set2 = set(str2)
    
    # 计算交集和并集
    intersection = set1.intersection(set2)
    union = set1.union(set2)
    
    # 避免除零错误
    if len(union) == 0:
        return 0.0
    
    # 计算 Jaccard 相似度
    return len(intersection) / len(union)


def extract_article_clause(text: str) -> tuple[str, str]:
    """
    从文本中提取条款信息
    
    Args:
        text: 包含法律条款的文本
    
    Returns:
        (条款, 款项) 的元组,如 ("第十九条", "第三款")
    """
    # 提取条款 (第X条)
    article_pattern = r'第[一二三四五六七八九十百千万]+条'
    article_match = re.search(article_pattern, text)
    article = article_match.group(0) if article_match else ""
    
    # 提取款项 (第X款)
    clause_pattern = r'第[一二三四五六七八九十百千万]+款'
    clause_match = re.search(clause_pattern, text)
    clause = clause_match.group(0) if clause_match else ""
    
    return article, clause


def align_legal_basis(llm_output: str, threshold: float = 0.3) -> str:
    """
    将 LLM 输出的法律依据对齐到标准法律条款
    
    使用 Jaccard 相似度匹配最相似的标准条款
    
    Args:
        llm_output: LLM 输出的法律依据文本
        threshold: 最低相似度阈值,默认 0.3
    
    Returns:
        对齐后的标准法律条款,如果匹配失败则返回原文
    """
    if not llm_output or not isinstance(llm_output, str):
        return llm_output
    
    # 提取条款和款项
    article, clause = extract_article_clause(llm_output)
    
    # 如果没有提取到条款,直接返回原文
    if not article:
        logger.debug(f"未能从法律依据中提取条款: {llm_output}")
        return llm_output
    
    # 构建候选键列表
    candidates = []
    if clause:
        # 如果有款项,优先匹配 "第X条第X款"
        full_key = f"{article}{clause}"
        candidates.append(full_key)
    # 也尝试只匹配条款
    candidates.append(article)
    
    # 在标准映射中查找最佳匹配
    best_match = None
    best_score = 0.0
    
    for candidate in candidates:
        for standard_key in IMPLEMENTATION_TO_REGULATION_MAP.keys():
            # 计算 Jaccard 相似度
            score = jaccard_similarity(candidate, standard_key)
            
            if score > best_score:
                best_score = score
                best_match = standard_key
    
    # 如果找到足够相似的匹配
    if best_match and best_score >= threshold:
        aligned_text = f"《实施办法》{best_match}"
        logger.debug(f"法律对齐: {llm_output} -> {aligned_text} (相似度: {best_score:.2f})")
        return aligned_text
    else:
        logger.warning(f"法律对齐失败: {llm_output} (最高相似度: {best_score:.2f} < {threshold})")
        return llm_output


# 测试用例
if __name__ == "__main__":
    # 测试数据
    test_cases = [
        "《实施办法》第十九条第三款",
        "第十九条第三款",
        "实施办法第十九条",
        "第九条第一款",
        "《公平竞争审查条例实施办法》第十五条第二款",
        "根据第二十三条的规定",
        "无效的法律条款",
    ]
    
    print("=" * 60)
    print("法律字段对齐测试")
    print("=" * 60)
    
    for test_input in test_cases:
        print(f"\n输入: {test_input}")
        result = align_legal_basis(test_input)
        print(f"输出: {result}")
        print("-" * 40)
