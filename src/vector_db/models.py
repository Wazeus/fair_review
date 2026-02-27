"""向量数据库创建数据模型。"""

from pydantic import BaseModel, ConfigDict, Field


class MeasureKeyword(BaseModel):
    """法规措施中的关键词"""

    model_config = ConfigDict(populate_by_name=True)

    keyword: str = Field(alias="keyWord")
    derivative_keyword_list: list[dict] = Field(alias="derivativeKeywordList", default_factory=list)


class Measure(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    measures_name: str = Field(alias="measuresName")
    measures_unifi_id: str = Field(alias="measuresUnifiId")
    api_reference: str = Field(alias="apiReference")
    policy_rule_id: str = Field(alias="policyRuleId", default="")
    policy_rule_name: str = Field(alias="policyRuleName", default="")
    produce_effects: str = Field(alias="produceEffects", default="")
    keyword: list[MeasureKeyword] = Field(alias="keywordList", default_factory=list)


class Annotation(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    labeled_anno_id: str = Field(alias="labeledAnnoId")
    annotation_content: str = Field(alias="annotationContent")
    anno_compliance_type_name: str = Field(alias="annoComplianceTypeName")
    anno_violation_type: str = Field(alias="annoViolationType")
    anno_keys_list: list[str] = Field(alias="annoKeysList", default_factory=list)
    anno_semantic: str = Field(alias="annoSemantic")
    analyze_content: str = Field(alias="analyzeContent")
    update_suggestion: str = Field(alias="updateSuggestion")
    conclusion: str = Field(alias="conclusion")
    measures_list: list[Measure] = Field(alias="measuresList")


class Case(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    labeled_article_id: str = Field(alias="labeledArticleId")
    article_titile: str = Field(alias="articleTitile")
    article_content: str = Field(alias="articleContent")
    article_sign_category: str = Field(alias="articleSignCategory")
    upload_date: str = Field(alias="uploadDate")
    annotations: list[Annotation]


class DerivativeKeyWord(BaseModel):
    """法规措施的衍生关键词"""

    model_config = ConfigDict(populate_by_name=True)

    derivative_keyword_id: str = Field(alias="derivativeKeyWordId")
    derivative_keyword: str = Field(alias="derivativeKeyWord")
    method: str
    explanation: str


class KeyWord(BaseModel):
    """法规措施的关键词"""

    model_config = ConfigDict(populate_by_name=True)

    keyword_id: str = Field(alias="keyWordId")
    keyword: str = Field(alias="keyWord")
    derivative_keywords: list[DerivativeKeyWord] = Field(alias="derivativeKeyWords", default_factory=list)


class PolicyMeasure(BaseModel):
    """来自 annotation_policy_relation.json 的法规措施"""

    model_config = ConfigDict(populate_by_name=True)

    measures_unifi_id: str = Field(alias="measuresUnifiId")
    api_reference: str = Field(alias="apiReference")
    content: str
    produce_effects: str = Field(alias="produceEffects", default="")
    keyword: list[KeyWord] = Field(default_factory=list)


class PolicyRule(BaseModel):
    """包含多个措施的法规条款"""

    model_config = ConfigDict(populate_by_name=True)

    policy_rule_id: str = Field(alias="policyRuleId")
    policy_rule_name: str = Field(alias="policyRuleName")
    measures: list[PolicyMeasure]
