"""灵活的 Checker - 支持运行时切换模型"""

import json
import os
from pathlib import Path
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from loguru import logger

from .config import Config, ModelConfig
from ..utils.lsc import sub_useless_tag
from ..alignment.text_aligner import align_to_original
from ..alignment.law_aligner import align_legal_basis
from json_repair import repair_json


class FlexibleChecker:
    """支持运行时切换模型的公平竞争审查检查器"""

    def __init__(self, config: Config, model_config: ModelConfig, api_key: str | None = None) -> None:
        """
        初始化 FlexibleChecker

        Args:
            config: 配置对象（用于获取 prompt 路径等）
            model_config: 模型配置（模型名称、base_url 等）
            api_key: API Key，如果为 None 则从环境变量读取
        """
        self.config = config
        self.model_config = model_config

        # 获取 API Key
        if api_key is None:
            api_key = os.getenv(model_config.api_key_env, "")

        # 使用传入的模型配置创建 LLM 客户端
        self.llm = self._create_llm(model_config, api_key)

    def _create_llm(self, model_config: ModelConfig, api_key: str):
        """根据模型配置创建 LLM 实例"""
        import httpx

        from langchain_openai import ChatOpenAI

        if model_config.provider == "google":
            from langchain_google_genai import ChatGoogleGenerativeAI

            return ChatGoogleGenerativeAI(
                model=model_config.model_name,
                api_key=api_key,
                temperature=model_config.temperature,
            )

        # 使用同步 HTTP 客户端，避免在子线程中的事件循环问题
        # 设置 limits=... 以控制连接池大小
        return ChatOpenAI(
            model=model_config.model_name,
            api_key=api_key,
            base_url=model_config.base_url if model_config.base_url else None,
            temperature=model_config.temperature,
            # 使用同步客户端（Langchain 会在异步调用中在线程池中运行）
            http_client=httpx.Client(
                timeout=60.0,
                limits=httpx.Limits(max_keepalive_connections=5, max_connections=10),
            ),
        )

    def _load_prompt_file(self, file_path: Path) -> str:
        """读取 Prompt 文件的辅助函数"""
        if not file_path.exists():
            raise FileNotFoundError(f"Prompt 文件不存在: {file_path}")

        with open(file_path, encoding="utf-8") as f:
            return f.read().strip()

    def _save_llm_output(
        self, 
        document_id: str, 
        chunk_id: str, 
        llm_output: str,
        system_prompt: str,
        user_prompt: str
    ) -> None:
        """
        保存 LLM 原始输出到文件（用于调试提示词）
        
        Args:
            document_id: 文档 ID
            chunk_id: 文档片段 ID
            llm_output: LLM 的原始输出
            system_prompt: 系统提示词
            user_prompt: 用户提示词
        """
        try:
            from ..utils.paths import LLM_OUTPUTS_DIR, ensure_directory_exists
            
            # 确保输出目录存在
            output_dir = ensure_directory_exists(LLM_OUTPUTS_DIR)
            
            # 生成文件名（使用时间戳避免覆盖）
            from datetime import datetime
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"{document_id}_{chunk_id}_{timestamp}.txt"
            output_path = output_dir / filename
            
            # 写入文件
            with open(output_path, "w", encoding="utf-8") as f:
                f.write("=" * 80 + "\n")
                f.write(f"文档ID: {document_id}\n")
                f.write(f"片段ID: {chunk_id}\n")
                f.write(f"模型: {self.model_config.name} ({self.model_config.id})\n")
                f.write(f"时间: {timestamp}\n")
                f.write("=" * 80 + "\n\n")
                
                f.write("【系统提示词】\n")
                f.write("-" * 80 + "\n")
                f.write(system_prompt + "\n\n")
                
                f.write("【用户提示词】\n")
                f.write("-" * 80 + "\n")
                f.write(user_prompt + "\n\n")
                
                f.write("【LLM 原始输出】\n")
                f.write("-" * 80 + "\n")
                f.write(llm_output + "\n")
                f.write("=" * 80 + "\n")
            
            logger.debug(f"💾 LLM 输出已保存到: {output_path}")
            
        except Exception as e:
            logger.debug(f"⚠️ 保存 LLM 输出失败: {e}")


    async def check_async(
        self,
        document_id: str,
        chunk_id: str,
        chunk_content: str,
        context_text: str,
    ) -> dict[str, Any] | None:
        """
        异步审查政策文档片段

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
            user_prompt_text = user_prompt_template.replace(
                self.config.prompt_placeholder_context, context_text
            ).replace(self.config.prompt_placeholder_content, chunk_content)

            # 3. 构建消息列表
            messages = [SystemMessage(content=system_prompt_text), HumanMessage(content=user_prompt_text)]

            # 4. 异步调用模型
            logger.debug(f"正在审查: {document_id}-{chunk_id} (使用模型: {self.model_config.name})")
            response = await self.llm.ainvoke(messages)
            content = response.content.strip()

            # 4.5. 保存 LLM 原始输出到文件（用于调试提示词）
            self._save_llm_output(document_id, chunk_id, content, system_prompt_text, user_prompt_text)

            # 5. 使用兼容性更强的解析方法
            cleaned_content = sub_useless_tag(content)
            
            try:
                # 尝试直接解析
                result_json = json.loads(cleaned_content, strict=False)
            except Exception as e:
                logger.debug(f"标准JSON解析失败，尝试修复: {e}")
                try:
                    # 尝试修复JSON
                    result_json = repair_json(cleaned_content, return_objects=True)
                except Exception as e2:
                    logger.debug(f"JSON修复失败: {e2}")
                    result_json = {"summary": "解析异常", "violations": []}

            # 检查 result_json 是否为字典类型
            if not isinstance(result_json, dict):
                logger.debug(f"⚠️ 警告: LLM 返回的不是字典格式，而是 {type(result_json).__name__}")
                logger.debug(f"返回内容: {result_json}")
                if isinstance(result_json, list) and len(result_json) > 0:
                    result_json = (
                        result_json[0]
                        if isinstance(result_json[0], dict)
                        else {"summary": "解析异常", "violations": []}
                    )
                else:
                    result_json = {"summary": "解析异常", "violations": []}

            # --- 对齐 original_content 和 legal_basis 到原文 (异步版本) ---
            violations = result_json.get("violations", [])
            if violations:
                # 先过滤低置信度的违规项
                filtered_violations = []
                for v in violations:
                    if isinstance(v, dict):
                        confidence_score = v.get("confidence_score", 1.0)  # 默认为 1.0（高置信度）
                        
                        # 如果置信度低于阈值，跳过该违规项
                        if confidence_score <= self.config.confidence_threshold:
                            logger.debug(
                                f"⚠️ 过滤低置信度违规项: confidence={confidence_score:.2f} < threshold={self.config.confidence_threshold:.2f}"
                            )
                            continue
                        
                        filtered_violations.append(v)
                
                # 更新 violations 列表
                violations = filtered_violations
                result_json["violations"] = violations
                
                # 对齐原文和法律依据
                for v in violations:
                    if isinstance(v, dict):
                        violation_details = v.get("violation_details", {})
                        if isinstance(violation_details, dict):
                            # 对齐 original_content
                            if "original_content" in violation_details:
                                ai_extracted = violation_details["original_content"]
                                aligned_content = align_to_original(ai_extracted, chunk_content)
                                violation_details["original_content"] = aligned_content
                                logger.debug(f"原文对齐: {ai_extracted[:30] + '...' if len(ai_extracted) > 30 else ai_extracted} -> {aligned_content[:30] + '...' if len(aligned_content) > 30 else aligned_content}")
                            
                            # 对齐 legal_basis
                            if "legal_basis" in violation_details:
                                legal_basis = violation_details["legal_basis"]
                                if isinstance(legal_basis, str):
                                    aligned_legal = align_legal_basis(legal_basis)
                                    violation_details["legal_basis"] = aligned_legal
                                    logger.debug(f"法律对齐: {legal_basis} -> {aligned_legal}")

            logger.debug(f"✅ {document_id}-{chunk_id} 审查完成: {result_json.get('summary', '无摘要')}")

            if violations:
                logger.debug(f"发现 {len(violations)} 处违规:")
                for v in violations:
                    if isinstance(v, dict):
                        matched_source = v.get("matched_source", "未知来源")
                        violation_details = v.get("violation_details", {})
                        if isinstance(violation_details, dict):
                            violation_type = violation_details.get("violation_type", "未知类型")
                        else:
                            violation_type = str(violation_details)
                        logger.debug(f"  - [{matched_source}] {violation_type}")
                    else:
                        logger.debug(f"  - {v}")

            return result_json

        except FileNotFoundError as e:
            logger.debug(f"❌ 错误: 找不到 Prompt 文件 - {e}")
            return None
        except json.JSONDecodeError:
            logger.debug("❌ JSON 解析失败，原始返回内容:")
            logger.debug(f"{content}")
            return None
        except Exception as e:
            import traceback

            logger.debug(f"❌ 发生未知错误: {e}")
            logger.debug(f"错误详情: {traceback.format_exc()}")
            return None

    def check(self, document_id: str, chunk_id: str, chunk_content: str, context_text: str) -> dict[str, Any] | None:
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
            user_prompt_text = user_prompt_template.replace(
                self.config.prompt_placeholder_context, context_text
            ).replace(self.config.prompt_placeholder_content, chunk_content)

            # 3. 构建消息列表
            messages = [SystemMessage(content=system_prompt_text), HumanMessage(content=user_prompt_text)]

            # 4. 调用模型
            logger.debug(
                f"正在审查: {document_id}-{chunk_id} (使用模型: {self.model_config.name} [{self.model_config.id}])"
            )
            response = self.llm.invoke(messages)
            content = response.content.strip()

            # 4.5. 保存 LLM 原始输出到文件（用于调试提示词）
            self._save_llm_output(document_id, chunk_id, content, system_prompt_text, user_prompt_text)

            # 5. 使用兼容性更强的解析方法
            cleaned_content = sub_useless_tag(content)
            
            try:
                # 尝试直接解析
                result_json = json.loads(cleaned_content, strict=False)
            except Exception as e:
                logger.debug(f"标准JSON解析失败，尝试修复: {e}")
                try:
                    # 尝试修复JSON
                    result_json = repair_json(cleaned_content, return_objects=True)
                except Exception as e2:
                    logger.debug(f"JSON修复失败: {e2}")
                    result_json = {"summary": "解析异常", "violations": []}

            # 检查 result_json 是否为字典类型
            if not isinstance(result_json, dict):
                logger.debug(f"⚠️ 警告: LLM 返回的不是字典格式，而是 {type(result_json).__name__}")
                logger.debug(f"返回内容: {result_json}")
                if isinstance(result_json, list) and len(result_json) > 0:
                    result_json = (
                        result_json[0]
                        if isinstance(result_json[0], dict)
                        else {"summary": "解析异常", "violations": []}
                    )
                else:
                    result_json = {"summary": "解析异常", "violations": []}

            # --- 对齐 original_content 和 legal_basis 到原文 (同步版本) ---
            violations = result_json.get("violations", [])
            if violations:
                # 先过滤低置信度的违规项
                filtered_violations = []
                for v in violations:
                    if isinstance(v, dict):
                        confidence_score = v.get("confidence_score", 1.0)  # 默认为 1.0（高置信度）
                        
                        # 如果置信度低于阈值，跳过该违规项
                        if confidence_score < self.config.confidence_threshold:
                            logger.debug(
                                f"⚠️ 过滤低置信度违规项: confidence={confidence_score:.2f} < threshold={self.config.confidence_threshold:.2f}"
                            )
                            continue
                        
                        filtered_violations.append(v)
                
                # 更新 violations 列表
                violations = filtered_violations
                result_json["violations"] = violations
                
                # 对齐原文和法律依据
                for v in violations:
                    if isinstance(v, dict):
                        violation_details = v.get("violation_details", {})
                        if isinstance(violation_details, dict):
                            # 对齐 original_content
                            if "original_content" in violation_details:
                                ai_extracted = violation_details["original_content"]
                                aligned_content = align_to_original(ai_extracted, chunk_content)
                                violation_details["original_content"] = aligned_content
                                logger.debug(f"原文对齐: {ai_extracted[:30] + '...' if len(ai_extracted) > 30 else ai_extracted} -> {aligned_content[:30] + '...' if len(aligned_content) > 30 else aligned_content}")
                            
                            # 对齐 legal_basis
                            if "legal_basis" in violation_details:
                                legal_basis = violation_details["legal_basis"]
                                if isinstance(legal_basis, str):
                                    aligned_legal = align_legal_basis(legal_basis)
                                    violation_details["legal_basis"] = aligned_legal
                                    logger.debug(f"法律对齐: {legal_basis} -> {aligned_legal}")

            logger.debug(f"✅ {document_id}-{chunk_id} 审查完成: {result_json.get('summary', '无摘要')}")

            if violations:
                logger.debug(f"发现 {len(violations)} 处违规:")
                for v in violations:
                    if isinstance(v, dict):
                        matched_source = v.get("matched_source", "未知来源")
                        violation_details = v.get("violation_details", {})
                        if isinstance(violation_details, dict):
                            violation_type = violation_details.get("violation_type", "未知类型")
                        else:
                            violation_type = str(violation_details)
                        logger.debug(f"  - [{matched_source}] {violation_type}")
                    else:
                        logger.debug(f"  - {v}")

            return result_json

        except FileNotFoundError as e:
            logger.debug(f"❌ 错误: 找不到 Prompt 文件 - {e}")
            return None
        except json.JSONDecodeError:
            logger.debug("❌ JSON 解析失败，原始返回内容:")
            logger.debug(f"{content}")
            return None
        except Exception as e:
            import traceback

            logger.debug(f"❌ 发生未知错误: {e}")
            logger.debug(f"错误详情: {traceback.format_exc()}")
            return None


# 全局配置缓存（延迟加载）
_config_cache: Config | None = None


def _get_config() -> Config:
    """获取配置实例（延迟加载）"""
    global _config_cache
    if _config_cache is None:
        _config_cache = Config()
    return _config_cache


def get_available_models() -> dict[str, ModelConfig]:
    """获取所有可用模型的配置字典（key 为 id）"""
    config = _get_config()
    return {m.id: m for m in config.models}


def get_model_config(model_id: str) -> ModelConfig | None:
    """根据模型 id 获取配置"""
    models = get_available_models()
    return models.get(model_id)


def get_available_model_names() -> list[str]:
    """获取所有可用模型的显示名称列表"""
    config = _get_config()
    return [m.name for m in config.models]


def get_model_id_by_name(name: str) -> str | None:
    """根据显示名称获取模型 id"""
    config = _get_config()
    for m in config.models:
        if m.name == name:
            return m.id
    return None


def get_model_name_by_id(model_id: str) -> str | None:
    """根据模型 id 获取显示名称"""
    config = get_model_config(model_id)
    return config.name if config else None


def get_default_model_id() -> str:
    """获取默认模型 id"""
    config = _get_config()
    return config.default_model
