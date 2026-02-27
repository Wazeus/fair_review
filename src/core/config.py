"""公平竞争审查系统配置管理。"""

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from dotenv import load_dotenv


@dataclass(frozen=True)
class ModelConfig:
    """单个模型的配置"""

    id: str  # 唯一标识（不应改变，用于历史记录关联）
    name: str  # 显示名称（可以随意修改，用于 UI 显示）
    provider: str  # 提供商名称
    model_name: str  # API 调用的模型名称
    api_key_env: str  # 环境变量名
    base_url: str  # API Base URL
    temperature: float = 0.1


def load_toml_config() -> dict[str, Any]:
    """从 config.toml 加载配置，配置文件必须存在"""
    # 获取项目根目录
    config_file = Path(__file__).resolve().parent.parent.parent / "config.toml"

    if not config_file.exists():
        raise FileNotFoundError(f"配置文件不存在: {config_file}")

    with open(config_file, "rb") as f:
        return tomllib.load(f)


# 加载 TOML 配置
_toml_config = load_toml_config()


def _get_required(config: dict[str, Any], key: str, section: str) -> Any:
    """获取必需的配置项，缺少时报错"""
    if key not in config:
        raise KeyError(f"配置文件缺少必需项: [{section}].{key}")
    return config[key]


@dataclass(frozen=True)
class Config:
    """配置类，从环境变量和 config.toml 读取"""

    # ========== 模型配置 ==========
    models: list[ModelConfig] = field(init=False)
    default_model: str = field(init=False)

    # ========== 路径配置 ==========
    root_path: Path = field(default_factory=lambda: Path(__file__).resolve().parent.parent.parent)
    log_dir: Path = field(init=False)
    prompts_dir: Path = field(init=False)

    actual_violations_file: Path = field(init=False)
    review_history_file: Path = field(init=False)
    test_history_file: Path = field(init=False)

    # ========== ChromaDB 配置 ==========
    chroma_host: str = field(init=False)
    chroma_port: str = field(init=False)
    chroma_collections: list[str] = field(init=False)

    # ========== 检索配置 ==========
    recall_k_per_collection: int = field(init=False)
    merged_total_k: int = field(init=False)
    vector_distance_relevance_threshold: float = field(init=False)
    retrieve_mode: str = field(init=False)

    # ========== Rerank 配置 ==========
    keep_per_source: int = field(init=False)
    final_total_k: int = field(init=False)
    rerank_model: str = field(init=False)
    rerank_base_url: str = field(init=False)
    rerank_api_key: str = field(init=False)  # 从环境变量读取
    rerank_models_map: dict[str, str] = field(init=False)  # model_id -> model_name

    # ========== Embedding 配置 ==========
    embedding_model: str = field(init=False)
    embedding_base_url: str = field(init=False)
    embedding_api_key: str = field(init=False)  # 从环境变量读取
    embedding_dimensions: int = field(init=False)
    embedding_models_map: dict[str, str] = field(init=False)  # model_id -> model_name

    # ========== 全局配置 ==========
    api_concurrency: int = field(init=False)

    # ========== Checker 配置 ==========
    checker_temperature: float = field(init=False)
    system_prompt_file: Path = field(init=False)
    user_prompt_file: Path = field(init=False)
    prompt_placeholder_context: str = field(init=False)
    prompt_placeholder_content: str = field(init=False)
    confidence_threshold: float = field(init=False)

    # ========== 测试配置 ==========
    test_rounds: int = field(init=False)
    max_workers: int = field(init=False)

    # ========== 文本处理配置 ==========
    chunk_mode: str = field(init=False)

    def __post_init__(self):
        """初始化路径和配置"""
        # 加载环境变量
        load_dotenv()

        root_path = self.root_path

        # 全局配置
        global_config = _get_required(_toml_config, "global", "root")
        object.__setattr__(self, "api_concurrency", _get_required(global_config, "concurrency", "global"))

        # 路径配置
        paths_config = _get_required(_toml_config, "paths", "root")
        object.__setattr__(self, "log_dir", root_path / _get_required(paths_config, "log_dir", "paths"))
        object.__setattr__(self, "prompts_dir", root_path / _get_required(paths_config, "prompts_dir", "paths"))
        object.__setattr__(
            self,
            "actual_violations_file",
            root_path / _get_required(paths_config, "actual_violations_file", "paths"),
        )
        object.__setattr__(
            self,
            "review_history_file",
            root_path / _get_required(paths_config, "review_history_file", "paths"),
        )
        object.__setattr__(
            self,
            "test_history_file",
            root_path / _get_required(paths_config, "test_history_file", "paths"),
        )

        # ChromaDB 配置
        chroma_config = _get_required(_toml_config, "chroma", "root")
        object.__setattr__(self, "chroma_host", _get_required(chroma_config, "host", "chroma"))
        object.__setattr__(self, "chroma_port", _get_required(chroma_config, "port", "chroma"))
        object.__setattr__(self, "chroma_collections", _get_required(chroma_config, "collections", "chroma"))

        # 检索配置
        retrieval_config = _get_required(_toml_config, "retrieval", "root")
        object.__setattr__(
            self, "recall_k_per_collection", _get_required(retrieval_config, "recall_k_per_collection", "retrieval")
        )
        object.__setattr__(self, "merged_total_k", _get_required(retrieval_config, "merged_total_k", "retrieval"))
        object.__setattr__(
            self,
            "vector_distance_relevance_threshold",
            _get_required(retrieval_config, "vector_distance_relevance_threshold", "retrieval"),
        )
        object.__setattr__(self, "retrieve_mode", _get_required(retrieval_config, "retrieve_mode", "retrieval"))

        # Rerank 配置
        rerank_config = _get_required(_toml_config, "rerank", "root")
        object.__setattr__(self, "keep_per_source", _get_required(rerank_config, "keep_per_source", "rerank"))
        object.__setattr__(self, "final_total_k", _get_required(rerank_config, "final_total_k", "rerank"))

        # Rerank 模型配置
        rerank_models_config = _get_required(_toml_config, "rerank_models", "root")
        object.__setattr__(self, "rerank_model", _get_required(rerank_models_config, "default_model", "rerank_models"))
        object.__setattr__(self, "rerank_base_url", _get_required(rerank_models_config, "base_url", "rerank_models"))
        rerank_api_key_env = _get_required(rerank_models_config, "api_key_env", "rerank_models")
        object.__setattr__(self, "rerank_api_key", os.getenv(rerank_api_key_env, ""))
        # 构建模型映射表 (排除非模型字段)
        rerank_models_map = {}
        rerank_reserved_keys = {"default_model", "base_url", "api_key_env"}
        for key, value in rerank_models_config.items():
            if key not in rerank_reserved_keys and isinstance(value, str):
                rerank_models_map[key] = value
        object.__setattr__(self, "rerank_models_map", rerank_models_map)

        # Embedding 配置
        embedding_config = _get_required(_toml_config, "embedding_models", "root")
        object.__setattr__(
            self, "embedding_model", _get_required(embedding_config, "default_model", "embedding_models")
        )
        object.__setattr__(self, "embedding_base_url", _get_required(embedding_config, "base_url", "embedding_models"))
        embedding_api_key_env = _get_required(embedding_config, "api_key_env", "embedding_models")
        object.__setattr__(self, "embedding_api_key", os.getenv(embedding_api_key_env, ""))
        object.__setattr__(
            self, "embedding_dimensions", _get_required(embedding_config, "dimensions", "embedding_models")
        )
        # 构建模型映射表 (排除非模型字段)
        embedding_models_map = {}
        reserved_keys = {"default_model", "base_url", "api_key_env", "dimensions"}
        for key, value in embedding_config.items():
            if key not in reserved_keys and isinstance(value, str):
                embedding_models_map[key] = value
        object.__setattr__(self, "embedding_models_map", embedding_models_map)

        # Checker 配置
        checker_config = _get_required(_toml_config, "checker", "root")
        object.__setattr__(self, "checker_temperature", _get_required(checker_config, "temperature", "checker"))
        object.__setattr__(
            self,
            "system_prompt_file",
            root_path / _get_required(checker_config, "system_prompt_file", "checker"),
        )
        object.__setattr__(
            self, "user_prompt_file", root_path / _get_required(checker_config, "user_prompt_file", "checker")
        )
        object.__setattr__(
            self, "prompt_placeholder_context", _get_required(checker_config, "placeholder_context", "checker")
        )
        object.__setattr__(
            self, "prompt_placeholder_content", _get_required(checker_config, "placeholder_content", "checker")
        )
        object.__setattr__(
            self, "confidence_threshold", _get_required(checker_config, "confidence_threshold", "checker")
        )

        # 测试配置
        test_config = _get_required(_toml_config, "test", "root")
        object.__setattr__(self, "test_rounds", _get_required(test_config, "default_rounds", "test"))
        object.__setattr__(self, "max_workers", _get_required(test_config, "max_workers", "test"))

        # 文本处理配置
        processing_config = _get_required(_toml_config, "processing", "root")
        object.__setattr__(self, "chunk_mode", _get_required(processing_config, "chunk_mode", "processing"))

        # LLM 模型配置
        llm_models_config = _get_required(_toml_config, "llm_models", "root")
        object.__setattr__(self, "default_model", _get_required(llm_models_config, "default_model", "llm_models"))

        # 解析模型列表 (从 llm_models.aliyuncs 等子表)
        model_list = []
        for provider_key, provider_models in llm_models_config.items():
            if provider_key == "default_model":
                continue
            if isinstance(provider_models, list):
                for m in provider_models:
                    model_list.append(
                        ModelConfig(
                            id=_get_required(m, "id", f"llm_models.{provider_key}"),
                            name=_get_required(m, "name", f"llm_models.{provider_key}"),
                            provider=_get_required(m, "provider", f"llm_models.{provider_key}"),
                            model_name=_get_required(m, "model_name", f"llm_models.{provider_key}"),
                            api_key_env=_get_required(m, "api_key_env", f"llm_models.{provider_key}"),
                            base_url=_get_required(m, "base_url", f"llm_models.{provider_key}"),
                            temperature=m.get("temperature", 0.1),
                        )
                    )
        object.__setattr__(self, "models", model_list)

        # 环境变量覆盖 (优先级最高)
        self._apply_env_overrides()

    def _apply_env_overrides(self):
        """应用环境变量覆盖配置"""
        mode = os.getenv("RETRIEVE_MODE", "").strip().lower()
        if mode in ("merged", "per_collection"):
            object.__setattr__(self, "retrieve_mode", mode)

        threshold_env = os.getenv("VECTOR_DISTANCE_RELEVANCE_THRESHOLD")
        if threshold_env is not None:
            try:
                object.__setattr__(self, "vector_distance_relevance_threshold", float(threshold_env))
            except ValueError:
                pass

        rounds_env = os.getenv("TEST_ROUNDS")
        if rounds_env is not None:
            try:
                object.__setattr__(self, "test_rounds", int(rounds_env))
            except ValueError:
                pass

        chroma_host_env = os.getenv("CHROMA_HOST")
        if chroma_host_env:
            object.__setattr__(self, "chroma_host", chroma_host_env)

        chroma_port_env = os.getenv("CHROMA_PORT")
        if chroma_port_env:
            object.__setattr__(self, "chroma_port", chroma_port_env)

    @classmethod
    def reload_config(cls) -> None:
        """重新加载 TOML 配置（用于热更新）"""
        global _toml_config
        _toml_config = load_toml_config()
