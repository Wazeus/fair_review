# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 项目概述

公平竞争审查系统 (Fair Review System) - 基于 RAG (检索增强生成) 的智能政策合规分析工具。系统通过向量检索历史违规案例库，识别政策文件中违反《公平竞争审查条例》的条款并提供修改建议。

## 常用命令

### 服务启动

```bash
# 启动 FastAPI 接口服务 (端口 8502)
python api.py

# 启动 ChromaDB 向量数据库服务 (端口 8001)
uv run python scripts/start_chroma_server.py

# 初始化/重建 ChromaDB 数据 (切换 embedding 模型时需要)
uv run python scripts/init_chroma_data.py --force
```

### 开发工具

```bash
# 添加依赖
uv add <package-name>

# 运行所有测试
uv run pytest

# 运行单个测试文件
uv run pytest tests/test_chunk.py -v

# 代码检查
uv run ruff check src/
uv run mypy src/
```

## 核心架构

### 审查工作流 (src/core/workflow.py)

系统采用四步异步工作流处理文档：

1. **文档切片**: `split_text_by_model()` 将政策文本切分为 chunks
2. **向量化**: 批量生成 embeddings (同步/异步)
3. **检索知识库**: 向量召回 + 距离阈值过滤 + CrossEncoder 重排序
4. **LLM 审查**: 并发调用 LLM 分析每个 chunk 并汇总结果

关键函数: `run_check_workflow_async()` - 支持直接传入文本或文件路径。

### 模块组织

```
src/
├── core/          # 核心业务逻辑
│   ├── config.py          # Config 类，从 config.toml 和环境变量加载配置
│   ├── workflow.py        # 异步审查工作流 (generate_embeddings_async, batch_retrieve, batch_rerank, batch_check_async)
│   ├── checker.py         # LLM 审查逻辑
│   ├── checker_flexible.py # FlexibleChecker，支持运行时切换模型
│   ├── models.py          # Pydantic 数据模型 (CheckResult, Violation, ViolationDetails)
│   └── main.py           # CLI 入口
├── retrieval/       # 向量检索相关
│   ├── chroma_db.py       # ChromaDB 连接管理
│   ├── retrieve.py         # Retriever 类，向量召回逻辑
│   └── rerank.py          # CrossEncoder 重排序 (同步/异步)
├── processing/      # 文本处理
│   ├── embedding.py       # Embedding 生成 (GLM API)
│   ├── chunk.py           # 文本分块
│   └── file_loader.py     # 文件加载 (.docx, .pdf)
├── alignment/       # 对齐工具
│   ├── law_aligner.py      # 法律依据对齐
│   ├── law_mapping.py      # 法律条目映射
│   └── text_aligner.py     # 原文对齐
└── utils/          # 工具函数
    ├── stats.py           # 统计计算 (准确率、误判率)
    ├── lsc.py             # 法律相似性计算
    └── paths.py           # 路径管理
```

### 检索模式

系统支持两种检索模式 (通过 `config.toml` 的 `retrieve_mode` 配置):

- **"per_collection"**: 每个集合各取 `recall_k_per_collection` 条，rerank 后每源保留 `keep_per_source` 条
- **"merged"**: 两库合并共取 `merged_total_k` 条，rerank 后保留 `final_total_k` 条

向量距离阈值 `vector_distance_relevance_threshold` 过滤无关文档。

### 模型配置

支持多模型切换，通过 `config.toml` 的 `[llm_models]` 配置：

```toml
[[llm_models.aliyuncs]]
id = "deepseek-v3.2"
name = "DeepSeek-V3.2"
provider = "DashScope"
model_name = "deepseek-v3.2"
api_key_env = "DASHSCOPE_API_KEY"
base_url = "https://dashscope.aliyuncs.com/compatible-mode/v1"
temperature = 0.0
```

`FlexibleChecker` 类支持运行时切换模型。

### 置信度过滤

LLM 输出包含 `confidence_score` 字段 (0.0-1.0)，低于 `config.checker.confidence_threshold` 的违规项会被自动过滤。详见 `docs/confidence_filtering.md`。

## 环境变量

必需的环境变量 (在 `.env` 文件中配置):

- `SILICONFLOW_API_KEY`: Embedding 和 Rerank 模型 API Key
- `DASHSCOPE_API_KEY`: LLM API Key
- `CHROMA_HOST` (可选): ChromaDB 服务器地址
- `CHROMA_PORT` (可选): ChromaDB 端口

可覆盖配置的环境变量:

- `RETRIEVE_MODE`: 检索模式 ("merged" 或 "per_collection")
- `VECTOR_DISTANCE_RELEVANCE_THRESHOLD`: 向量距离阈值
- `TEST_ROUNDS`: 测试轮数

## API 接口

FastAPI 服务提供以下接口:

- `POST /api/review`: 提交文本进行审查，返回违规详情列表
- `GET /health`: 健康检查

API 文档: http://localhost:8502/docs
