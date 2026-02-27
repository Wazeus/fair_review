"""提示词 API 测试"""

import pytest
from fastapi.testclient import TestClient

from src.api.app import app
from src.prompts_manager.manager import PromptManager


@pytest.fixture
def client(tmp_path):
    """使用临时目录覆盖 PromptManager，隔离测试文件"""
    import src.api.v1.prompts as prompts_module

    prompts_module._manager = PromptManager(tmp_path)
    return TestClient(app)


class TestListPrompts:
    def test_empty(self, client):
        resp = client.get("/api/v1/prompts/list")
        assert resp.status_code == 200
        assert resp.json() == []

    def test_returns_files(self, client, tmp_path):
        import src.api.v1.prompts as m

        m._manager = PromptManager(tmp_path)
        (tmp_path / "a.md").write_text("hello")
        (tmp_path / "b.md").write_text("world")

        resp = client.get("/api/v1/prompts/list")
        assert resp.status_code == 200
        names = [item["filename"] for item in resp.json()]
        assert "a.md" in names
        assert "b.md" in names


class TestGetPrompt:
    def test_get_existing(self, client, tmp_path):
        import src.api.v1.prompts as m

        m._manager = PromptManager(tmp_path)
        (tmp_path / "test.md").write_text("# 测试提示词", encoding="utf-8")

        resp = client.get("/api/v1/prompts/test.md")
        assert resp.status_code == 200
        assert resp.json()["content"] == "# 测试提示词"
        assert resp.json()["filename"] == "test.md"

    def test_get_not_found(self, client):
        resp = client.get("/api/v1/prompts/nonexistent.md")
        assert resp.status_code == 404

    def test_get_invalid_extension(self, client):
        resp = client.get("/api/v1/prompts/test.txt")
        assert resp.status_code == 404


class TestCreatePrompt:
    def test_create(self, client, tmp_path):
        import src.api.v1.prompts as m

        m._manager = PromptManager(tmp_path)

        resp = client.post("/api/v1/prompts/create", json={"filename": "new.md", "content": "内容"})
        assert resp.status_code == 201
        assert resp.json()["filename"] == "new.md"
        assert (tmp_path / "new.md").read_text(encoding="utf-8") == "内容"

    def test_create_conflict(self, client, tmp_path):
        import src.api.v1.prompts as m

        m._manager = PromptManager(tmp_path)
        (tmp_path / "exists.md").write_text("已存在")

        resp = client.post("/api/v1/prompts/create", json={"filename": "exists.md", "content": "新内容"})
        assert resp.status_code == 409

    def test_create_invalid_extension(self, client):
        resp = client.post("/api/v1/prompts/create", json={"filename": "bad.txt", "content": "x"})
        assert resp.status_code == 422


class TestUpdatePrompt:
    def test_update(self, client, tmp_path):
        import src.api.v1.prompts as m

        m._manager = PromptManager(tmp_path)
        (tmp_path / "edit.md").write_text("旧内容")

        resp = client.put("/api/v1/prompts/update", json={"filename": "edit.md", "content": "新内容"})
        assert resp.status_code == 200
        assert (tmp_path / "edit.md").read_text(encoding="utf-8") == "新内容"

    def test_update_not_found(self, client):
        resp = client.put("/api/v1/prompts/update", json={"filename": "ghost.md", "content": "x"})
        assert resp.status_code == 404


class TestDeletePrompt:
    def test_delete(self, client, tmp_path):
        import src.api.v1.prompts as m

        m._manager = PromptManager(tmp_path)
        (tmp_path / "del.md").write_text("删我")

        resp = client.request("DELETE", "/api/v1/prompts/delete", json={"filename": "del.md"})
        assert resp.status_code == 200
        assert not (tmp_path / "del.md").exists()

    def test_delete_not_found(self, client):
        resp = client.request("DELETE", "/api/v1/prompts/delete", json={"filename": "ghost.md"})
        assert resp.status_code == 404
