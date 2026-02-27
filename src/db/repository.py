"""违规项数据仓库"""

from datetime import datetime

from loguru import logger

from ..core.models import Violation
from .connection import DBConnection
from .models import ViolationRecord


class ViolationRepository:
    """违规项仓库"""

    def __init__(self, db_path: str | None = None):
        """初始化仓库。

        Args:
            db_path: 数据库文件路径
        """
        self.db = DBConnection(db_path)
        self.db.init_tables()

    def insert(self, violation: Violation) -> ViolationRecord:
        """插入违规项记录。

        Args:
            violation: 违规项

        Returns:
            插入的记录（含数据库自增 violation_id）
        """
        conn = self.db.connect()
        cursor = conn.cursor()

        now = datetime.now().isoformat()

        cursor.execute(
            """
            INSERT INTO violations (
                original_content, legal_basis, analysis,
                modify_suggestion, risk_level, score, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
            (
                violation.original_content,
                violation.legal_basis,
                violation.analysis,
                violation.modify_suggestion,
                violation.risk_level,
                -1,
                now,
                now,
            ),
        )

        conn.commit()

        violation_id = cursor.lastrowid

        record = ViolationRecord(
            violation_id=violation_id,
            original_content=violation.original_content,
            legal_basis=violation.legal_basis,
            analysis=violation.analysis,
            modify_suggestion=violation.modify_suggestion,
            risk_level=violation.risk_level,
            score=-1,
            created_at=now,
            updated_at=now,
        )

        logger.info("插入违规项记录: {}", violation_id)
        return record

    def update_score(self, violation_id: int, score: int) -> bool:
        """更新违规项的评分

        Args:
            violation_id: 违规项 ID
            score: 评分 (-1=未确认, 0-100=评分)

        Returns:
            是否更新成功
        """
        conn = self.db.connect()
        cursor = conn.cursor()

        now = datetime.now().isoformat()

        cursor.execute(
            """
            UPDATE violations
            SET score = ?, updated_at = ?
            WHERE violation_id = ?
        """,
            (score, now, violation_id),
        )

        conn.commit()

        if cursor.rowcount > 0:
            logger.info("更新违规项评分: {} -> {}", violation_id, score)
            return True
        else:
            logger.warning("未找到违规项: {}", violation_id)
            return False

    def get_by_id(self, violation_id: int) -> ViolationRecord | None:
        """根据 ID 获取违规项记录

        Args:
            violation_id: 违规项 ID

        Returns:
            违规项记录，不存在则返回 None
        """
        conn = self.db.connect()
        cursor = conn.cursor()

        cursor.execute(
            """
            SELECT * FROM violations WHERE violation_id = ?
        """,
            (violation_id,),
        )

        row = cursor.fetchone()
        if row:
            return ViolationRecord.from_dict(dict(row))
        return None

    def get_all_by_score(self, score: int = -1) -> list[ViolationRecord]:
        """根据评分获取违规项记录

        Args:
            score: 评分，默认为 -1 (未确认)

        Returns:
            违规项记录列表
        """
        conn = self.db.connect()
        cursor = conn.cursor()

        cursor.execute("SELECT * FROM violations WHERE score = ?", (score,))

        return [ViolationRecord.from_dict(dict(row)) for row in cursor.fetchall()]
