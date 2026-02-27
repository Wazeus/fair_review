"""文本预处理模块。"""

import re


def preprocess_text(text: str) -> str:
    """
    对输入文本进行预处理：
    1. 删除所有水平空白符（空格、Tab、全角空格等）
    2. 将连续换行符合并为单个 \\n
    3. 去除首尾空白
    """
    text = re.sub(r"[ \t\r\f\v\u3000]+", "", text)
    text = re.sub(r"\n+", "\n", text)
    return text.strip()
