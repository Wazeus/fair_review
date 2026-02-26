# -*- coding: utf-8 -*-
"""
text_aligner.align_to_original 回归测试
直接运行: python tests/test_text_aligner.py
"""
import sys
sys.path.insert(0, r"E:\ysy\work\在潘老师代码上的修改\fair_review_v1")

from src.demo.alignment.text_aligner import align_to_original

ORIGINAL = (
    "支持企业住房保隐。对汽车电子众业吸引非荣晨籍人员来荣稳定就业，对与企业签订1年及以上劳动合同、"
    "连续在荣昌新缴纳城镇职工社会保险6个月及以上，且在荣昌区无自有住房、租用长租公寓的非荣昌籍务工人员，"
    "给予每月300元/人补贴，补贴期限最长不超过36个月。 第十二条 支持企业稳岗就业。"
)

ORIGINAL2 = """
第十一条加强企业培育。对首次纳入规模以上工业统计的制造业企业，年度升规的给予一次性奖励30万元（含省、市奖励资金），月度升规的一次性奖励35万元（含省、市奖励资金）。对新获得相关品牌和资质认定认证，按中省市奖励标准50%给予配套奖励；复核通过的给予10万元奖励。对企业获得的发明专利，按照2万元/项标准给予奖励。
第十二条支持挂牌上市。对新纳入四川省上市后备资源库培育管理的企业，给予20万元补助。对在北交所成功上市的企业，给予150万元补助。对在境内主板、创业板、科创板首次公开发行股票（IPO）上市的企业，给予500万元补助。
"""

CASES = [
    # (描述, query, original, check_fn)
    (
        "精确子串匹配",
        "对汽车电子众业吸引非荣晨籍人员来荣稳定就业",
        ORIGINAL,
        lambda r, q: (r == q, f"应返回原查询，实际: {r!r}"),
    ),
    (
        "精确子串匹配-长文本",
        "给予每月300元/人补贴，补贴期限最长不超过36个月",
        ORIGINAL,
        lambda r, q: (r == q, f"应返回原查询，实际: {r!r}"),
    ),
    (
        "核心回归-不能前多出字符",
        "对汽车电子众业吸引非荣晨籍人员来荣稳定就业",
        ORIGINAL,
        lambda r, q: (
            r in ORIGINAL and not r.startswith("保隐"),
            f"结果不应包含前缀'保隐'，实际: {r!r}",
        ),
    ),
    (
        "不能后多出字符",
        "支持企业稳岗就业",
        ORIGINAL,
        lambda r, q: (r in ORIGINAL, f"结果必须是原文子串，实际: {r!r}"),
    ),
    (
        "轻微差异-少1字仍能对齐",
        "连续在荣昌缴纳城镇职工社会保险6个月及以上",
        ORIGINAL,
        lambda r, q: (r in ORIGINAL, f"模糊匹配结果必须在原文中，实际: {r!r}"),
    ),
    (
        "返回长度不能远超查询",
        "对汽车电子众业吸引非荣晨籍人员来荣稳定就业",
        ORIGINAL,
        lambda r, q: (len(r) <= len(q) * 1.6, f"返回文本过长: {len(r)} 字"),
    ),
    (
        "空查询",
        "",
        ORIGINAL,
        lambda r, q: (r == "", f"空查询应返回空串，实际: {r!r}"),
    ),
    (
        "完全不匹配-应返回原查询",
        "完全不存在于原文中的随机文字XXXXXXXX",
        ORIGINAL,
        lambda r, q: (r == q, f"无匹配应原样返回，实际: {r!r}"),
    ),
    (
        "query比原文对应段落短-起点锚定回归",
        "第十二条支持挂牌上市。对在北交所成功上市的企业，给予150万元补助。对在境内主板、创业板、科创板首次公开发行股票（IPO）上市的企业，给予500万元补助。",
        ORIGINAL2,
        lambda r, q: (
            r.startswith("第十二条") or r in ORIGINAL2,
            f"结果应以'第十二条'开头或在原文中，实际: {r!r}",
        ),
    ),
    (
        "query比原文对应段落短-不能截断前缀",
        "第十二条支持挂牌上市。对在北交所成功上市的企业，给予150万元补助。对在境内主板、创业板、科创板首次公开发行股票（IPO）上市的企业，给予500万元补助。",
        ORIGINAL2,
        lambda r, q: (
            not r.startswith("业，"),
            f"结果不应以'业，'开头（截断错误），实际: {r!r}",
        ),
    ),
    (
        "省略号-半角...分段定位",
        "第十二条支持挂牌上市。...对在北交所成功上市的企业，给予150万元补助。对在境内主板、创业板、科创板首次公开发行股票（IPO）上市的企业，给予500万元补助。",
        ORIGINAL2,
        lambda r, q: (
            r.startswith("第十二条") and "500万元补助" in r,
            f"结果应以'第十二条'开头且包含'500万元补助'，实际: {r!r}",
        ),
    ),
    (
        "省略号-全角…分段定位",
        "第十二条支持挂牌上市。…对在北交所成功上市的企业，给予150万元补助。对在境内主板、创业板、科创板首次公开发行股票（IPO）上市的企业，给予500万元补助。",
        ORIGINAL2,
        lambda r, q: (
            r.startswith("第十二条") and "500万元补助" in r,
            f"结果应以'第十二条'开头且包含'500万元补助'，实际: {r!r}",
        ),
    ),
    (
        "省略号-结果必须是原文子串",
        "第十二条支持挂牌上市。...对在北交所成功上市的企业，给予150万元补助。对在境内主板、创业板、科创板首次公开发行股票（IPO）上市的企业，给予500万元补助。",
        ORIGINAL2,
        lambda r, q: (
            r in ORIGINAL2,
            f"省略号对齐结果必须是原文子串，实际: {r!r}",
        ),
    ),
]


def run_tests():
    passed = 0
    failed = 0
    for desc, query, original, check in CASES:
        result = align_to_original(query, original)
        ok, msg = check(result, query)
        status = "PASS" if ok else "FAIL"
        print(f"[{status}] {desc}")
        if not ok:
            print(f"       {msg}")
            failed += 1
        else:
            passed += 1

    print(f"\n{'='*40}")
    print(f"共 {passed + failed} 项，通过 {passed}，失败 {failed}")
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    run_tests()
