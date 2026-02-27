import json
import re
from io import BytesIO
from typing import TypeVar

import ijson
from json_repair import repair_json
from loguru import logger
from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


def sub_useless_tag(content: str) -> str:
    """
    去除无用标签，提取核心JSON内容
    """
    return re.sub(
        r".*?<result>|</result>.*?|<think>.*?</think>|```json|```|\[\[ ## data ## \]\]|\[\[ ## completed ## \]\]",
        "",
        content,
        flags=re.DOTALL,
    ).strip()


def parse_lm_output(content: str, model: type[T]) -> T | None:
    """
    解析LLM输出为Pydantic模型

    Args:
        content: LLM输出内容
        model: Pydantic模型类

    Returns:
        解析后的模型实例，失败返回None
    """
    # 去除无用标签
    cleaned_content = sub_useless_tag(content)

    try:
        # 尝试直接解析
        data = json.loads(cleaned_content, strict=False)
        # 确保data是字典类型
        if isinstance(data, dict):
            return model(**data)
        else:
            logger.warning(f"JSON解析结果不是字典类型，而是: {type(data)}")
            return None
    except Exception as e:
        logger.debug(f"标准JSON解析失败，尝试修复: {e}")
        try:
            # 尝试修复JSON
            data = repair_json(cleaned_content, return_objects=True)
            # 确保修复后的数据是字典类型
            if isinstance(data, dict):
                return model(**data)
            elif isinstance(data, list) and len(data) > 0 and isinstance(data[0], dict):
                # 如果返回的是列表，尝试取第一个元素
                logger.warning("repair_json返回列表，尝试使用第一个元素")
                return model(**data[0])
            else:
                logger.error(f"repair_json返回的数据类型不正确: {type(data)}, 内容: {data}")
                return None
        except Exception as e2:
            logger.error(f"JSON修复并解析失败: {e2}")
            return None


def parse_card_lm_output(content: str, model: type[T], card_key: str = None) -> T | None:
    """
    解析包含列表字段的LLM输出（支持流式解析降级）

    Args:
        content: LLM输出内容
        model: Pydantic模型类
        card_key: 列表字段的键名

    Returns:
        解析后的模型实例
    """
    if card_key is None:
        return parse_lm_output(content, model)

    # 去除无用标签
    cleaned_content = sub_useless_tag(content)
    list_data = []

    try:
        # 尝试整体解析
        data = json.loads(cleaned_content, strict=False)
        if isinstance(data, dict):
            return model(**data)
        else:
            logger.warning(f"JSON解析结果不是字典类型，而是: {type(data)}")
            # 如果是列表，尝试构造字典
            if isinstance(data, list):
                return model(**{card_key: data})
            return None
    except Exception:
        logger.warning(f"普通解析无法解析数据，使用ijson解析: {cleaned_content[:100]}...")
        try:
            # 使用ijson流式解析列表项 - 修复编码问题
            content_bytes = cleaned_content.encode("utf-8")
            for data in ijson.items(BytesIO(content_bytes), f"{card_key}.item"):
                list_data.append(data)
            return model(**{card_key: list_data})
        except Exception as e:
            logger.error(f"ijson无法解析，异常: {e}")
            # 最后尝试repair_json
            try:
                data = repair_json(cleaned_content, return_objects=True)
                if isinstance(data, dict):
                    return model(**data)
                elif isinstance(data, list):
                    # 如果repair_json返回列表，构造字典
                    return model(**{card_key: data})
                else:
                    logger.error(f"repair_json返回的数据类型不正确: {type(data)}")
                    return None
            except Exception as e3:
                logger.error(f"最终解析失败: {e3}")
                # 如果所有解析都失败，返回空的模型实例
                try:
                    return model(**{card_key: []})
                except Exception:
                    return None
