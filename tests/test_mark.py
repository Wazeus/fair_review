"""标注模块测试"""

from src.mark import Label, Marker, MarkRequest, mark_result


def test_marker_reasonable():
    """测试标记为合理"""
    request = MarkRequest(
        violation_id="test-001",
        original_content="测试内容",
        legal_basis="《公平竞争审查条例》第5条",
        analysis="该条款存在地方保护倾向",
        modify_suggestion="删除限制条款",
        risk_level="高",
    )

    marker = Marker(annotator="test_user")
    result = marker.mark_reasonable(request, comment="符合实际情况")

    assert result.violation_id == "test-001"
    assert result.label == Label.REASONABLE
    assert result.annotator == "test_user"
    assert result.comment == "符合实际情况"


def test_marker_unreasonable():
    """测试标记为不合理"""
    request = MarkRequest(
        violation_id="test-002",
        original_content="测试内容",
        legal_basis="《公平竞争审查条例》第5条",
        analysis="该条款存在地方保护倾向",
        modify_suggestion="删除限制条款",
        risk_level="高",
    )

    marker = Marker()
    result = marker.mark_unreasonable(request)

    assert result.violation_id == "test-002"
    assert result.label == Label.UNREASONABLE


def test_mark_result_function():
    """测试便捷标注函数"""
    request = MarkRequest(
        violation_id="test-003",
        original_content="测试内容",
        legal_basis="《公平竞争审查条例》第5条",
        analysis="该条款存在地方保护倾向",
        modify_suggestion="删除限制条款",
        risk_level="高",
    )

    result = mark_result(request, Label.REASONABLE, annotator="system", comment="自动标注")

    assert result.violation_id == "test-003"
    assert result.label == Label.REASONABLE
    assert result.annotator == "system"


if __name__ == "__main__":
    test_marker_reasonable()
    test_marker_unreasonable()
    test_mark_result_function()
    print("所有测试通过!")
