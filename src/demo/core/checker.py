import json
from pathlib import Path

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from loguru import logger

from .config import Config
from ..utils.lsc import sub_useless_tag
from ..alignment.text_aligner import align_to_original
from ..alignment.law_aligner import align_legal_basis
from json_repair import repair_json


class Checker:
    """公平竞争审查检查器"""

    def __init__(self, config: Config) -> None:
        """
        初始化 Checker

        Args:
            config: 配置对象
        """
        self.config = config

        # 初始化 LLM 客户端（使用 config 配置）
        self.llm = ChatOpenAI(
            temperature=config.checker_temperature,
            model=config.deepseek_model,
            openai_api_key=config.deepseek_api_key,
            openai_api_base=config.deepseek_base_url,
        )

    def _load_prompt_file(self, file_path: Path) -> str:
        """读取 Prompt 文件的辅助函数"""
        if not file_path.exists():
            raise FileNotFoundError(f"Prompt 文件不存在: {file_path}")

        with open(file_path, encoding="utf-8") as f:
            return f.read().strip()

    def check(self, document_id: str, chunk_id: str, chunk_content: str, context_text: str) -> dict | None:
        """
        审查政策文档片段

        Args:
            document_id: 文档 ID
            chunk_id: 文档片段 ID
            chunk_content: 待审查的文档内容
            context_text: 相关案例与法规的上下文文本

        Returns:
            审查结果字典，包含 summary、violations 等字段，失败时返回 None
        """
        try:
            # 1. 读取 Prompt 文件（使用 config 配置的路径）
            system_prompt_text = self._load_prompt_file(self.config.system_prompt_file)
            user_prompt_template = self._load_prompt_file(self.config.user_prompt_file)

            # 2. 填充动态内容 (User Prompt)
            # 使用 replace 避免 Python .format() 与 Prompt 中的 JSON 大括号冲突
            # 使用 config 中配置的占位符
            user_prompt_text = user_prompt_template.replace(
                self.config.prompt_placeholder_context, context_text
            ).replace(self.config.prompt_placeholder_content, chunk_content)

            # 3. 构建消息列表 (Best Practice)
            messages = [SystemMessage(content=system_prompt_text), HumanMessage(content=user_prompt_text)]

            # 4. 调用模型
            logger.debug("正在审查: {} ...", f"{document_id}-{chunk_id}")
            response = self.llm.invoke(messages)
            content = response.content.strip()

            # 5. 使用兼容性更强的解析方法
            cleaned_content = sub_useless_tag(content)
            
            try:
                # 尝试直接解析
                result_json = json.loads(cleaned_content, strict=False)
            except Exception as e:
                logger.debug("标准JSON解析失败，尝试修复: {}", e)
                try:
                    # 尝试修复JSON
                    result_json = repair_json(cleaned_content, return_objects=True)
                except Exception as e2:
                    logger.debug("JSON修复失败: {}", e2)
                    result_json = {"summary": "解析异常", "violations": []}

            # 检查 result_json 是否为字典类型
            if not isinstance(result_json, dict):
                logger.debug("⚠️ 警告: LLM 返回的不是字典格式，而是 {}", type(result_json).__name__)
                logger.debug("返回内容: {}", result_json)
                # 如果是列表，尝试取第一个元素
                if isinstance(result_json, list) and len(result_json) > 0:
                    result_json = (
                        result_json[0]
                        if isinstance(result_json[0], dict)
                        else {"summary": "解析异常", "violations": []}
                    )
                else:
                    result_json = {"summary": "解析异常", "violations": []}

            # --- 对齐 original_content 和 legal_basis 到原文 ---
            violations = result_json.get("violations", [])
            if violations:
                for v in violations:
                    if isinstance(v, dict):
                        violation_details = v.get("violation_details", {})
                        if isinstance(violation_details, dict):
                            # 对齐 original_content
                            if "original_content" in violation_details:
                                ai_extracted = violation_details["original_content"]
                                aligned_content = align_to_original(ai_extracted, chunk_content)
                                violation_details["original_content"] = aligned_content
                                logger.debug("原文对齐: {} -> {}", 
                                           ai_extracted[:30] + "..." if len(ai_extracted) > 30 else ai_extracted,
                                           aligned_content[:30] + "..." if len(aligned_content) > 30 else aligned_content)
                            
                            # 对齐 legal_basis
                            if "legal_basis" in violation_details:
                                legal_basis = violation_details["legal_basis"]
                                if isinstance(legal_basis, str):
                                    aligned_legal = align_legal_basis(legal_basis)
                                    violation_details["legal_basis"] = aligned_legal
                                    logger.debug("法律对齐: {} -> {}", legal_basis, aligned_legal)

            # --- 打印结果演示 ---
            logger.debug("✅ {}-{} 审查完成: {}", document_id, chunk_id, result_json.get("summary", "无摘要"))

            if violations:
                logger.debug("发现 {} 处违规:", len(violations))
                for v in violations:
                    # 安全地获取违规信息
                    if isinstance(v, dict):
                        matched_source = v.get("matched_source", "未知来源")
                        violation_details = v.get("violation_details", {})
                        if isinstance(violation_details, dict):
                            violation_type = violation_details.get("violation_type", "未知类型")
                        else:
                            violation_type = str(violation_details)
                        logger.debug("  - [{}] {}", matched_source, violation_type)
                    else:
                        logger.debug("  - {}", v)

            return result_json

        except FileNotFoundError as e:
            logger.debug("❌ 错误: 找不到 Prompt 文件 - {}", e)
            return None
        except json.JSONDecodeError:
            logger.debug("❌ JSON 解析失败，原始返回内容:")
            logger.debug("{}", content)
            return None
        except Exception as e:
            import traceback

            logger.debug("❌ 发生未知错误: {}", e)
            logger.debug("错误详情: {}", traceback.format_exc())
            return None


# --- 测试代码 ---
if __name__ == "__main__":
    from dotenv import load_dotenv

    from .config import Config

    load_dotenv()
    config = Config()

    # 创建 Checker 实例
    checker = Checker(config)

    # 模拟检索到的上下文
    mock_context = """
    【案例 2023-05】某市规定外地企业必须在本地设立分公司才能参与投标，被判定违规。
    【法规】《反垄断法》规定，行政机关不得滥用行政权力，制定含有排除、限制竞争内容的规定。
    """

    # 模拟待审查文档
    mock_doc = "本市规定：所有参与竞标的企业必须在本地注册分公司。"

    result_json = checker.check("TEST_001", "001", mock_doc, mock_context)
    logger.debug("{}", result_json)
