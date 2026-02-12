# Fair Review System

公平竞争审查系统 - 基于检索增强生成（RAG）的智能政策合规分析工具。

## 项目概述

本系统通过 RAG 技术，自动识别政策文件中的违反《公平竞争审查条例》的条款并提供修改建议。

- **案例匹配**：检索历史违规案例库，进行相似性匹配
- **规则验证**：基于《公平竞争审查条例实施办法》进行合规检查
- **本地重排序**：使用 CrossEncoder 模型优化检索结果排序
- **Web 界面**：Streamlit 构建的交互式审查界面
- **测试功能**：支持多轮测试，准确率/误判率统计分析

## 快速开始

### 前置要求

- Python 3.12+
- uv 包管理器
- CUDA 12.8+（支持本地重排序模型）
- DeepSeek API Key、GLM API Key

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
# 需要配置：DEEPSEEK_API_KEY、GLM_API_KEY 等
```

### 启动服务

#### FastAPI 接口服务

```bash
# 启动 FastAPI 服务
python api.py
```

API 服务地址：http://localhost:8502

- API 文档：http://localhost:8502/docs

## 功能模块

### API 接口（FastAPI）

提供 HTTP API 接口，支持程序化调用：

- **POST /api/review**: 提交文本进行审查
- **GET /health**: 健康检查

## 项目结构

```
fair_review/
├── src/
│   └── demo/                   # 核心业务逻辑
│       ├── config.py          # 配置管理
│       ├── workflow.py        # 审查工作流
│       ├── checker.py         # LLM 审查逻辑
│       ├── checker_flexible.py # 灵活的审查器
│       ├── retrieve.py        # 向量检索
│       ├── rerank.py          # 本地 CrossEncoder 重排序
│       ├── embedding.py       # 向量嵌入（GLM）
│       ├── chunk.py           # 文本分块
│       ├── stats.py           # 统计计算
│       ├── models.py          # 数据模型
│       ├── chroma_db.py       # ChromaDB 管理
│       ├── law_aligner.py     # 法律对齐
│       ├── law_mapping.py     # 法律映射
│       ├── text_aligner.py    # 文本对齐
│       ├── lsc.py             # 法律相似性计算
│       ├── file_loader.py     # 文件加载器
│       └── main.py            # 主程序
├── tests/                     # 测试文件
│   ├── test_chunk.py          # 分块测试
│   ├── test_multi_round.py    # 多轮测试
│   └── test_parallel_round.py # 并行多文件测试
├── scripts/                   # 脚本工具
│   ├── init_chroma_data.py   # 初始化 ChromaDB 数据
│   ├── start_chroma_server.py # 启动 ChromaDB 服务器
│   └── create_vector_db/      # 创建向量数据库
├── api.py                     # FastAPI 接口
├── config.toml                # 配置文件
├── pyproject.toml             # 项目配置
└── SCRIPTS.md                 # 脚本使用说明
```

## 开发者指南

### 常用命令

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

### 脚本工具

详见 [SCRIPTS.md](./SCRIPTS.md)

- **初始化 ChromaDB 数据**：`uv run python scripts/init_chroma_data.py`
- **启动 ChromaDB 服务**：`uv run python scripts/start_chroma_server.py`

## License

MIT
