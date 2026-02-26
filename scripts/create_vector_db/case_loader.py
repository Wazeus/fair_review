"""Load and manage historical cases."""

import json
from pathlib import Path

from .models import Annotation, Case
from src.demo.core.models import Embedding


class CaseLoader:
    def __init__(self, cases_dir: Path) -> None:
        self.cases_dir = cases_dir

    def load_all(self, limit: int | None = None) -> list[Case]:
        cases: list[Case] = []
        for case_file in self.cases_dir.glob("*.json"):
            with case_file.open(encoding="utf-8") as f:
                data = json.load(f)
                try:
                    cases.append(Case(**data))
                    if limit and len(cases) >= limit:
                        break
                except Exception as e:
                    print('犯错的文件：', case_file.name)
        return cases

    def convert_to_case_embeddings(self, cases: list[Case], output_file: Path | None = None) -> list[Embedding]:
        """将案例列表转换为本地持久化用的 embedding 数据，并保存为 JSONL
        
        Args:
            cases: 案例列表
            output_file: 输出文件路径，如果为 None 则使用默认路径 embedding_data/case_embeddings.jsonl
        """
        case_embeddings: list[Embedding] = []
        for case in cases:
            texts = self.case_to_text(case)
            for i, annotation in enumerate(case.annotations):
                metadata = {
                    "labeled_article_id": case.labeled_article_id,
                    "upload_date": case.upload_date,
                    "article_sign_category": case.article_sign_category,
                    "labeled_anno_id": annotation.labeled_anno_id,
                }
                case_embeddings.append(
                    Embedding(
                        document=texts[i],
                        embedding=[],
                        metadata=metadata,
                    )
                )

        # Pydantic 模型不能直接被 json.dump 序列化，这里先转成 dict
        serializable = [embedding.model_dump(by_alias=True) for embedding in case_embeddings]

        # 保存到本地
        if output_file is None:
            output_file = Path("embedding_data/case_embeddings.jsonl")
        
        # 确保输出目录存在
        output_file.parent.mkdir(parents=True, exist_ok=True)
        
        with output_file.open("w", encoding="utf-8") as f:
            for embedding in serializable:
                f.write(json.dumps(embedding, ensure_ascii=False) + "\n")
        return case_embeddings

    def annotation_to_text(self, annotation: Annotation) -> list[str]:
        lines: list[str] = []
        lines.append(f"标注内容: {annotation.annotation_content}")
        lines.append(f"违规类型: {annotation.anno_compliance_type_name}")
        lines.append(f"违规类型代码: {annotation.anno_violation_type}")
        lines.append(f"标注语义: {annotation.anno_semantic}")
        lines.append(f"标注关键词: {annotation.anno_keys_list}")
        lines.append(f"分析: {annotation.analyze_content}")
        lines.append(f"更新建议: {annotation.update_suggestion}")
        lines.append(f"结论: {annotation.conclusion}")
        if annotation.measures_list:
            lines.append("相关措施:")
            for measure in annotation.measures_list:
                lines.append(f"- 法规条款: {measure.policy_rule_name}")
                lines.append(f"- 内容: {measure.measures_name}")
                lines.append(f"- 关联政策条文: {measure.api_reference}")
                lines.append(f"- 产生效果: {measure.produce_effects}")
                if measure.keyword:
                    for kw in measure.keyword:
                        lines.append(f"- 关键词: {kw.keyword}")
                        if kw.derivative_keyword_list:
                            lines.append("    - 衍生关键词:")
                            for dkw in kw.derivative_keyword_list:
                                word = dkw.get("derivativeKeyWord") or str(dkw)
                                lines.append(f"{word}")

        return lines

    def case_to_text(self, case: Case) -> list[str]:
        """
        转换 case 为 text 格式，用于 embedding 向量化
        一个案例可能存在多个标注，每个标注可能存在多个关键词
        """
        lines_list: list[str] = []
        for annotation in case.annotations:
            lines: list[str] = []
            lines.append(f"标题: {case.article_titile}")
            lines.append(f"文章类别: {case.article_sign_category}")
            # lines.append(f"内容: {case.article_content}")
            lines.extend(self.annotation_to_text(annotation))
            lines_list.append("\n".join(lines))
        return lines_list

    def cases_to_text(self, cases: list[Case]) -> str:
        """Convert cases to text format for LLM context."""
        lines: list[str] = []
        for case in cases:
            lines.extend(self.case_to_text(case))
            lines.append("---")
        return "\n".join(lines)

    def case_to_metadata(self, case: Case) -> dict[str, str]:
        return {
            "labeled_article_id": case.labeled_article_id,
            "upload_date": case.upload_date,
            "article_sign_category": case.article_sign_category,
            "labeled_anno_id": case.annotations.labeled_anno_id,
        }


if __name__ == "__main__":
    case_loader = CaseLoader(Path("base_data/cases"))
    cases = case_loader.load_all()
    case_embeddings = case_loader.convert_to_case_embeddings(cases)
