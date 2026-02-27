"""标注逻辑模块。"""

from datetime import datetime

from ..db import ViolationRepository
from .models import MarkRequest, MarkResult


class Marker:
    """标注器类，用于对 LLM 输出结果进行标注。"""

    def __init__(self, annotator: str | None = None, db_path: str | None = None):
        """初始化标注器。

        Args:
            annotator: 标注人标识
            db_path: 数据库文件路径
        """
        self.annotator = annotator
        self.repo = ViolationRepository(db_path)

    def mark(
        self,
        request: MarkRequest,
        score: int,
        comment: str | None = None,
        update_db: bool = True,
    ) -> MarkResult:
        """对违规项进行标注。

        Args:
            request: 标注请求
            score: 评分 (-1=未确认, 0-100=评分)
            comment: 标注备注
            update_db: 是否更新数据库

        Returns:
            标注结果
        """
        result = MarkResult(
            violation_id=request.violation_id,
            score=score,
            mark_time=datetime.now().isoformat(),
            annotator=self.annotator,
            comment=comment,
        )

        if update_db:
            self.repo.update_score(request.violation_id, score)

        return result

    def mark_by_id(
        self,
        violation_id: int,
        score: int,
        comment: str | None = None,
    ) -> MarkResult | None:
        """直接通过 violation_id 进行标注，无需完整的 MarkRequest。

        Args:
            violation_id: 违规项 ID
            score: 评分 (-1=未确认, 0-100=评分)
            comment: 标注备注

        Returns:
            标注结果，violation_id 不存在时返回 None
        """
        success = self.repo.update_score(violation_id, score)
        if not success:
            return None

        return MarkResult(
            violation_id=violation_id,
            score=score,
            mark_time=datetime.now().isoformat(),
            annotator=self.annotator,
            comment=comment,
        )


def mark_result(
    request: MarkRequest,
    score: int,
    annotator: str | None = None,
    comment: str | None = None,
    db_path: str | None = None,
) -> MarkResult:
    """便捷函数：对违规项进行标注。

    Args:
        request: 标注请求
        score: 评分 (-1=未确认, 0-100=评分)
        annotator: 标注人标识
        comment: 标注备注
        db_path: 数据库文件路径

    Returns:
        标注结果
    """
    marker = Marker(annotator=annotator, db_path=db_path)
    return marker.mark(request, score, comment)
