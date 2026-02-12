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

```bash
# 重新导入（会删除原有集合）
uv run python scripts/init_chroma_data.py --force
```


### 启动前端 Streamlit

```bash
# 直接启动
uv run streamlit run streamlit_app/app.py

# 后台启动前端
nohup uv run streamlit run streamlit_app/app.py --server.headless true >> logs/streamlit.log 2>&1 &

# 监测日志
tail -f /home/fair_review/logs/streamlit.log
```

### 清除审查历史与测试历史

```bash
bash scripts/clear_history.sh
```


### 也可以使用`tmux`

```bash
tmux new -s chroma
uv run python scripts/start_chroma_server.py 2>&1 | tee logs/chroma.log
# 关闭后台
tmux kill-session -t chroma
# 连接回后台
tmux attach -t chroma

tmux new -s fr_demo
uv run streamlit run streamlit_app/app.py 2>&1 | tee logs/streamlit.log
# 关闭后台
tmux kill-session -t fr_demo
# 连接回后台
tmux attach -t fr_demo

```