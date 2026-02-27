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

