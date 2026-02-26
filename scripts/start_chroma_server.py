"""
ChromaDB 服务器启动脚本
使用方法: uv run python scripts/start_chroma_server.py
"""

import os
import sys
from pathlib import Path

# 将 src 目录添加到路径，以便导入 demo.config
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from dotenv import load_dotenv
from loguru import logger

try:
    import uvicorn
except ImportError:
    logger.error("请先安装依赖: uv sync")
    sys.exit(1)

from src.demo.core.config import Config


def start_server():
    """启动 ChromaDB HTTP 服务器"""
    load_dotenv()

    # 从 config.toml 读取配置
    config = Config()
    host = config.chroma_host
    port = int(config.chroma_port)

    # 数据目录相对于项目根目录
    persist_dir = config.root_path / "chroma_db"

    # 确保数据目录存在
    persist_dir.mkdir(exist_ok=True, parents=True)

    # 设置 ChromaDB 环境变量
    os.environ["IS_PERSISTENT"] = "1"
    os.environ["PERSIST_DIRECTORY"] = str(persist_dir.resolve())
    os.environ["ANONYMIZED_TELEMETRY"] = "False"

    logger.info("=" * 60)
    logger.info("🚀 启动 ChromaDB 服务器")
    logger.info("=" * 60)
    logger.info("📍 地址: http://{}:{}", host, port)
    logger.info("💾 数据目录: {}", persist_dir.resolve())
    logger.info("🛑 按 Ctrl+C 停止服务器")
    logger.info("=" * 60)

    try:
        # 使用 uvicorn 启动 ChromaDB
        logger.info("✅ 服务器配置完成，正在启动...")

        uvicorn.run(
            "chromadb.app:app",
            host=host,
            port=port,
            log_level="info",
        )

    except KeyboardInterrupt:
        logger.info("\n👋 服务器已停止")
        sys.exit(0)
    except Exception as e:
        logger.error("❌ 启动失败: {}", e)
        logger.info("\n💡 建议:")
        logger.info("  1. 检查端口 {} 是否被占用", port)
        logger.info("  2. 确认已安装依赖: uv sync")
        logger.info("  3. 查看详细文档: CHROMA_SERVER.md")
        logger.info("\n或尝试手动启动:")
        logger.info("  uv run uvicorn chromadb.app:app --host {} --port {}", host, port)
        sys.exit(1)


if __name__ == "__main__":
    start_server()
