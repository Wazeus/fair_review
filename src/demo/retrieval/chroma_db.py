import os

import chromadb
from dotenv import load_dotenv
from loguru import logger

# 加载环境变量
load_dotenv()


def _get_chroma_client():
    """获取 ChromaDB 服务器客户端"""
    host = os.getenv("CHROMA_HOST", "localhost")
    port = int(os.getenv("CHROMA_PORT", "8000"))
    logger.debug("连接 ChromaDB 服务器: {}:{}", host, port)
    try:
        client = chromadb.HttpClient(host=host, port=port)
        # 测试连接
        client.heartbeat()
        logger.debug("✅ ChromaDB 服务器连接成功")
        return client
    except Exception as e:
        logger.error("❌ 无法连接到 ChromaDB 服务器 {}:{}", host, port)
        logger.error("错误详情: {}", e)
        logger.info("💡 请确保 ChromaDB 服务器正在运行:")
        logger.info("   uv run python scripts/start_chroma_server.py")
        raise


def warmup(config) -> None:
    """
    预热 ChromaDB 连接

    Args:
        config: 配置对象
    """
    try:
        host = config.chroma_host
        port = int(config.chroma_port)
        client = chromadb.HttpClient(host=host, port=port)
        client.heartbeat()
        logger.debug("✅ ChromaDB 预热成功")
    except Exception as e:
        logger.warning("ChromaDB 预热失败: {}", e)

