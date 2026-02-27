"""提示词文件管理器"""

from datetime import datetime
from pathlib import Path

PROMPTS_DIR = Path(__file__).parent.parent.parent / "prompts"


class PromptManager:
    """管理 prompts/ 目录下的 .md 提示词文件"""

    def __init__(self, prompts_dir: Path | None = None):
        self.dir = prompts_dir or PROMPTS_DIR
        self.dir.mkdir(exist_ok=True)

    def list(self) -> list[dict]:
        """列出所有提示词文件。"""
        result = []
        for f in sorted(self.dir.glob("*.md")):
            stat = f.stat()
            result.append(
                {
                    "filename": f.name,
                    "size": stat.st_size,
                    "updated_at": datetime.fromtimestamp(stat.st_mtime).isoformat(),
                }
            )
        return result

    def get(self, filename: str) -> str | None:
        """读取提示词内容，文件不存在返回 None"""
        path = self._safe_path(filename)
        if path is None or not path.exists():
            return None
        return path.read_text(encoding="utf-8")

    def create(self, filename: str, content: str) -> bool:
        """创建新提示词文件，已存在返回 False"""
        path = self._safe_path(filename)
        if path is None or path.exists():
            return False
        path.write_text(content, encoding="utf-8")
        return True

    def update(self, filename: str, content: str) -> bool:
        """更新提示词内容，文件不存在返回 False"""
        path = self._safe_path(filename)
        if path is None or not path.exists():
            return False
        path.write_text(content, encoding="utf-8")
        return True

    def delete(self, filename: str) -> bool:
        """删除提示词文件，文件不存在返回 False"""
        path = self._safe_path(filename)
        if path is None or not path.exists():
            return False
        path.unlink()
        return True

    def _safe_path(self, filename: str) -> Path | None:
        """校验文件名安全性，防止路径穿越，仅允许 .md 文件"""
        if not filename.endswith(".md") or "/" in filename or "\\" in filename:
            return None
        return self.dir / filename
