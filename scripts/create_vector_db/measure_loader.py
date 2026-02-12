"""Load and manage policy rules."""

import json
from pathlib import Path

from create_vector_db.models import PolicyMeasure
from demo.models import Embedding


class MeasureLoader:
    def __init__(self, measures_file: Path) -> None:
        self.measures_file = measures_file

    def load_all(self) -> list[PolicyMeasure]:
        with self.measures_file.open(encoding="utf-8") as f:
            data = json.load(f)
            # data 是一个包含 "measures" 列表的字典
            if isinstance(data, dict):
                measures_data = data.get("measures", [])
                return [PolicyMeasure(**item) for item in measures_data]
            # 兼容可能的列表格式
            elif isinstance(data, list):
                return [PolicyMeasure(**item) for item in data]
            return []

    def measure_to_text(self, measure: PolicyMeasure) -> str:
        """将法规措施列表转换为文本格式，用于 LLM 上下文"""
        lines: list[str] = []
        lines.append(f"法规条款: {measure.api_reference}")
        lines.append(f"内容: {measure.content}")
        if measure.keyword:
            lines.append("关键词:")
            for kw in measure.keyword:
                lines.append(f"{kw.keyword}")
                if kw.derivative_keywords:
                    lines.append("- 衍生关键词:")
                    for dkw in kw.derivative_keywords:
                        lines.append(f"  * 衍生关键词: {dkw.derivative_keyword}")
                        lines.append(f"  * 方法: {dkw.method}")
                        lines.append(f"  * 说明: {dkw.explanation}")
        return "\n".join(lines)

    def convert_to_rule_embeddings(self, measures: list[PolicyMeasure]) -> list[Embedding]:
        """将法规措施列表转换为本地持久化用的 embedding 数据，并保存为 JSONL"""
        embeddings: list[Embedding] = []
        for measure in measures:
            metadata = {
                "measures_unifi_id": measure.measures_unifi_id,
                "api_reference": measure.api_reference,
            }
            embeddings.append(
                Embedding(
                    document=self.measure_to_text(measure),
                    embedding=[],
                    metadata=metadata,
                )
            )
        return embeddings


if __name__ == "__main__":
    measure_loader = MeasureLoader(Path("base_data/annotation_policy_relation.json"))
    measures = measure_loader.load_all()
    embeddings = measure_loader.convert_to_rule_embeddings(measures)
    with Path("embedding_data/measure_embeddings.jsonl").open("w", encoding="utf-8") as f:
        # Pydantic 模型不能直接被 json.dump 序列化，这里先转成 dict
        serializable = [embedding.model_dump(by_alias=True) for embedding in embeddings]
        for embedding in serializable:
            f.write(json.dumps(embedding, ensure_ascii=False) + "\n")
