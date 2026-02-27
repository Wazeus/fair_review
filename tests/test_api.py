"""测试 API 接口可用性"""

import httpx
import pytest

BASE_URL = "http://localhost:8502"

# 测试用政策文本（含明显违规条款，用于验证审查功能）
SAMPLE_TEXT_WITH_VIOLATION = """
第一条 为促进本市经济发展，特制定本办法。

第二条 本市企业享有以下优惠政策：
（一）本地注册企业可享受税收减免，外地企业不得享受同等待遇；
（二）政府采购项目优先采购本地产品，外地产品须缴纳额外保证金；
（三）本地企业参与招投标无需提交资质证明，外地企业须提交完整资质材料。

第三条 本办法自发布之日起施行。
"""

# 测试用政策文本（无明显违规）
SAMPLE_TEXT_CLEAN = """
第一条 为规范市场秩序，促进公平竞争，制定本办法。

第二条 各类市场主体依法平等参与市场竞争，享有同等权利，承担同等义务。

第三条 本办法自发布之日起施行。
"""


@pytest.fixture(scope="module")
def client():
    """创建 httpx 客户端"""
    with httpx.Client(base_url=BASE_URL, timeout=60.0) as c:
        yield c


class TestHealth:
    def test_health_check(self, client: httpx.Client):
        """测试健康检查接口"""
        resp = client.get("/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data.get("status") == "ok"


class TestReview:
    def test_review_returns_200(self, client: httpx.Client):
        """测试审查接口返回 200"""
        resp = client.post("/api/review", json={"text": SAMPLE_TEXT_CLEAN})
        assert resp.status_code == 200

    def test_review_response_schema(self, client: httpx.Client):
        """测试响应结构包含必需字段"""
        resp = client.post("/api/review", json={"text": SAMPLE_TEXT_CLEAN})
        data = resp.json()
        assert "iscommercial" in data
        assert "analysisresult" in data
        assert "resultdetail" in data
        assert isinstance(data["resultdetail"], list)

    def test_review_clean_text_passes(self, client: httpx.Client):
        """测试无违规文本审查通过"""
        resp = client.post("/api/review", json={"text": SAMPLE_TEXT_CLEAN})
        data = resp.json()
        assert resp.status_code == 200
        # 无违规时 analysisresult 应为 True，resultdetail 为空列表
        assert data["analysisresult"] is True
        assert data["resultdetail"] == []

    def test_review_violation_text_detected(self, client: httpx.Client):
        """测试含违规文本被检出"""
        resp = client.post("/api/review", json={"text": SAMPLE_TEXT_WITH_VIOLATION})
        data = resp.json()
        assert resp.status_code == 200
        # 含违规时 analysisresult 应为 False，resultdetail 非空
        assert data["analysisresult"] is False
        assert len(data["resultdetail"]) > 0

    def test_review_violation_item_schema(self, client: httpx.Client):
        """测试违规详情字段结构"""
        resp = client.post("/api/review", json={"text": SAMPLE_TEXT_WITH_VIOLATION})
        data = resp.json()
        assert resp.status_code == 200
        if data["resultdetail"]:
            item = data["resultdetail"][0]
            assert "content" in item
            assert "measures" in item
            assert "analysis" in item
            assert "attribution" in item

    def test_review_empty_text(self, client: httpx.Client):
        """测试空文本请求"""
        resp = client.post("/api/review", json={"text": ""})
        # 空文本应返回 200 且无违规
        assert resp.status_code == 200
        data = resp.json()
        assert data["analysisresult"] is True

    def test_review_missing_text_field(self, client: httpx.Client):
        """测试缺少 text 字段时返回 422"""
        resp = client.post("/api/review", json={})
        assert resp.status_code == 422


class TestMark:
    @pytest.fixture(scope="class")
    def violation_id(self, client: httpx.Client) -> int:
        """先跑一次审查，拿到可用的 violation_id"""
        resp = client.post("/api/v1/review", json={"text": SAMPLE_TEXT_WITH_VIOLATION})
        assert resp.status_code == 200
        items = resp.json().get("result_detail", [])
        assert len(items) > 0, "审查结果为空，无法获取 violation_id"
        return items[0]["violation_id"]

    def test_mark_reasonable(self, client: httpx.Client, violation_id: int):
        """标注为 reasonable"""
        resp = client.post("/api/v1/mark", json={"violation_id": violation_id, "label": "reasonable"})
        assert resp.status_code == 200
        data = resp.json()
        assert data["violation_id"] == violation_id
        assert data["label"] == "reasonable"
        assert "mark_time" in data

    def test_mark_unreasonable(self, client: httpx.Client, violation_id: int):
        """标注为 unreasonable"""
        resp = client.post("/api/v1/mark", json={"violation_id": violation_id, "label": "unreasonable"})
        assert resp.status_code == 200
        assert resp.json()["label"] == "unreasonable"

    def test_mark_with_annotator(self, client: httpx.Client, violation_id: int):
        """带 annotator 字段"""
        resp = client.post(
            "/api/v1/mark",
            json={"violation_id": violation_id, "label": "reasonable", "annotator": "tester"},
        )
        assert resp.status_code == 200
        assert resp.json()["annotator"] == "tester"

    def test_mark_invalid_label(self, client: httpx.Client, violation_id: int):
        """无效 label 返回 422"""
        resp = client.post("/api/v1/mark", json={"violation_id": violation_id, "label": "invalid"})
        assert resp.status_code == 422

    def test_mark_not_found(self, client: httpx.Client):
        """不存在的 violation_id 返回 404"""
        resp = client.post("/api/v1/mark", json={"violation_id": 999999, "label": "reasonable"})
        assert resp.status_code == 404

    def test_mark_missing_fields(self, client: httpx.Client):
        """缺少必填字段返回 422"""
        resp = client.post("/api/v1/mark", json={"violation_id": 1})
        assert resp.status_code == 422


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
