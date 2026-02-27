# Fair Review System

公平竞争审查系统 - 基于检索增强生成（RAG）的智能政策合规分析工具。

## 项目概述

本系统通过 RAG 技术，自动识别政策文件中违反《公平竞争审查条例》的条款并提供修改建议。

- **案例匹配**：检索历史违规案例库，进行相似性匹配
- **规则验证**：基于《公平竞争审查条例实施办法》进行合规检查
- **本地重排序**：使用 CrossEncoder 模型优化检索结果排序
- **置信度过滤**：自动过滤低置信度违规项
- **测试功能**：支持多轮测试，准确率/误判率统计分析

## 快速开始

### 前置要求

- Python 3.12+
- uv 包管理器
- CUDA 12.8+（支持本地重排序模型）

### 安装

```bash
# 1. 安装 uv（如未安装）
pip install uv

# 2. 创建虚拟环境并安装依赖
uv venv
source .venv/bin/activate  # Linux/Mac
# 或 .venv\Scripts\activate  # Windows

uv sync

# 3. 配置环境变量（创建 .env 文件）
SILICONFLOW_API_KEY=your_key   # Embedding & Rerank 模型
DASHSCOPE_API_KEY=your_key     # LLM API
```

### 启动服务

```bash
# 启动 ChromaDB 向量数据库服务（端口 8001）
uv run python scripts/start_chroma_server.py

# 启动 FastAPI 接口服务（端口 8502）
python api.py
```

- API 文档：http://localhost:8502/docs

## API 接口

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/review` | 提交文本进行审查，返回违规详情列表 |
| GET  | `/health` | 健康检查 |

## 项目结构

```
fair_review/
├── src/
│   ├── core/              # 核心业务逻辑
│   │   ├── config.py          # 配置管理（config.toml + 环境变量）
│   │   ├── workflow.py        # 异步审查工作流
│   │   ├── checker.py         # LLM 审查逻辑
│   │   ├── checker_flexible.py # 运行时切换模型的审查器
│   │   └── models.py          # Pydantic 数据模型
│   ├── retrieval/         # 向量检索
│   │   ├── chroma_db.py       # ChromaDB 连接管理
│   │   ├── retrieve.py        # 向量召回
│   │   └── rerank.py          # CrossEncoder 重排序
│   ├── processing/        # 文本处理
│   │   ├── embedding.py       # Embedding 生成
│   │   ├── chunk.py           # 文本分块
│   │   ├── file_loader.py     # 文件加载（.docx/.pdf）
│   │   └── preprocess.py      # 文本预处理
│   ├── alignment/         # 对齐工具
│   │   ├── law_aligner.py     # 法律依据对齐
│   │   ├── law_mapping.py     # 法律条目映射
│   │   └── text_aligner.py    # 原文对齐
│   ├── api/               # API 层
│   │   └── v1/                # v1 路由（review、mark、prompts）
│   ├── db/                # 数据库
│   │   ├── connection.py      # 数据库连接
│   │   ├── models.py          # ORM 模型
│   │   └── repository.py      # 数据访问层
│   ├── mark/              # 标注模块
│   ├── prompts_manager/   # Prompt 管理
│   ├── vector_db/         # 向量库构建工具
│   └── utils/             # 工具函数
│       ├── paths.py           # 路径管理
│       ├── stats.py           # 统计计算
│       └── lsc.py             # 法律相似性计算
├── scripts/               # 脚本工具
│   ├── init_chroma_data.py    # 初始化/重建 ChromaDB 数据
│   └── start_chroma_server.py # 启动 ChromaDB 服务
├── tests/                 # 测试文件
├── prompts/               # Prompt 模板
├── api.py                 # FastAPI 入口
├── config.toml            # 配置文件
└── pyproject.toml         # 项目配置
```

## 开发者指南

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

# 初始化/重建 ChromaDB 数据（切换 embedding 模型时需要）
uv run python scripts/init_chroma_data.py --force
```

## License

MIT
