### 启动 API 服务

```bash
# 直接启动（端口 8502）
uv run uvicorn src.api.app:app --host 0.0.0.0 --port 8502

# 后台启动
nohup uv run uvicorn src.api.app:app --host 0.0.0.0 --port 8502 > logs/api.log 2>&1 &

# 开发模式（热重载）
uv run uvicorn src.api.app:app --host 0.0.0.0 --port 8502 --reload
```

API 文档：http://localhost:8502/docs


### 关闭 API 服务

```bash
# 查找进程
lsof -i :8502

# 终止进程
kill <PID>

# 或一步到位
kill $(lsof -ti :8502)
```


### 激活虚拟环境

```bash
source .venv/bin/activate
```


### 启动向量数据库 Chroma

```bash
# 直接启动
uv run python scripts/start_chroma_server.py

# 后台启动
nohup uv run python scripts/start_chroma_server.py > logs/chroma.log 2>&1 &

```


### 初始化向量数据库 Chroma

如果切换不同维度的 Embedding 模型，需要初始化数据库，保持维度一致
或是需要重新导入新的案例或法规

```bash
# 重新导入（会删除原有集合）
uv run python scripts/init_chroma_data.py --force
```

