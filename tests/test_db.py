"""数据库模块测试"""

import uuid

from src.core.models import Violation
from src.db import Label, ViolationRepository


def test_insert_and_query():
    """测试插入和查询"""
    db_name = f"file:mem_test1_{uuid.uuid4()}?mode=memory&cache=shared"
    repo = ViolationRepository(db_name)

    violation = Violation(
        CoD="test-001",
        original_content="测试内容",
        legal_basis="《公平竞争审查条例》第5条",
        analysis="该条款存在地方保护倾向",
        modify_suggestion="删除限制条款",
        risk_level="高",
    )

    record = repo.insert(violation)
    assert isinstance(record.violation_id, int)
    assert record.violation_id > 0
    assert record.label == Label.UNKNOWN

    # 查询
    found = repo.get_by_id(record.violation_id)
    assert found is not None
    assert found.original_content == "测试内容"
    assert found.label == Label.UNKNOWN


def test_update_label():
    """测试更新标签"""
    db_name = f"file:mem_test2_{uuid.uuid4()}?mode=memory&cache=shared"
    repo = ViolationRepository(db_name)

    violation = Violation(
        CoD="test-002",
        original_content="测试内容",
        legal_basis="《公平竞争审查条例》第5条",
        analysis="该条款存在地方保护倾向",
        modify_suggestion="删除限制条款",
        risk_level="高",
    )

    record = repo.insert(violation)

    # 更新标签
    success = repo.update_label(record.violation_id, Label.REASONABLE.value)
    assert success

    # 查询验证
    found = repo.get_by_id(record.violation_id)
    assert found is not None
    assert found.label == Label.REASONABLE


def test_get_all_by_label():
    """测试按标签查询"""
    db_name = f"file:mem_test3_{uuid.uuid4()}?mode=memory&cache=shared"
    repo = ViolationRepository(db_name)

    violations = [
        Violation(
            CoD="test-003",
            original_content=f"测试内容{i}",
            legal_basis="《公平竞争审查条例》第5条",
            analysis="测试分析",
            modify_suggestion="测试建议",
            risk_level="高",
        )
        for i in range(3)
    ]

    r0 = repo.insert(violations[0])
    r1 = repo.insert(violations[1])
    r2 = repo.insert(violations[2])

    repo.update_label(r0.violation_id, Label.REASONABLE.value)
    repo.update_label(r1.violation_id, Label.UNREASONABLE.value)

    # 查询合理的
    reasonable = repo.get_all_by_label(Label.REASONABLE)
    assert len(reasonable) == 1
    assert reasonable[0].violation_id == r0.violation_id

    # 查询未标注的
    unlabeled = repo.get_all_by_label(Label.UNKNOWN)
    assert len(unlabeled) == 1
    assert unlabeled[0].violation_id == r2.violation_id


if __name__ == "__main__":
    test_insert_and_query()
    test_update_label()
    test_get_all_by_label()
    print("所有测试通过!")
