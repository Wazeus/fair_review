"""SQLite 连接管理"""

import sqlite3
from pathlib import Path

from loguru import logger


class DBConnection:
    """数据库连接管理器"""

    _connections: dict[str, sqlite3.Connection] = {}

    def __init__(self, db_path: Path | str | None = None):
        """初始化数据库连接。

        Args:
            db_path: 数据库文件路径，默认为 ./data/violations.db
        """
        if db_path is None:
            db_path = Path(__file__).parent.parent.parent / "data" / "violations.db"

        self.db_path = str(db_path)
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)

    def connect(self) -> sqlite3.Connection:
        """获取数据库连接"""
        if self.db_path not in self._connections:
            logger.info("连接数据库: {}", self.db_path)
            self._connections[self.db_path] = sqlite3.connect(self.db_path)
            self._connections[self.db_path].row_factory = sqlite3.Row  # 返回字典形式
        return self._connections[self.db_path]

    def close(self):
        """关闭数据库连接"""
        if self.db_path in self._connections:
            self._connections[self.db_path].close()
            del self._connections[self.db_path]
            logger.info("数据库连接已关闭")

    def init_tables(self):
        """初始化数据库表"""
        conn = self.connect()
        cursor = conn.cursor()

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS violations (
                violation_id INTEGER PRIMARY KEY AUTOINCREMENT,
                original_content TEXT NOT NULL,
                legal_basis TEXT NOT NULL,
                analysis TEXT NOT NULL,
                modify_suggestion TEXT NOT NULL,
                risk_level TEXT NOT NULL,
                score INTEGER NOT NULL DEFAULT -1,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """
        )

        cursor.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_score ON violations(score)
        """
        )

        conn.commit()
        logger.info("数据库表初始化完成")
