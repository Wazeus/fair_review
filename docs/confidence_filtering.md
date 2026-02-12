# 置信度阈值过滤功能说明

## 功能概述

置信度阈值过滤功能允许你根据 LLM 输出的 `confidence_score` 字段自动过滤掉低置信度的违规项，从而提高审查结果的准确性和可靠性。

## 配置方式

在 `config.toml` 文件的 `[checker]` 部分添加 `confidence_threshold` 参数：

```toml
[checker]
# 置信度阈值过滤 (0.0 - 1.0)
# 低于此值的违规项将被过滤掉
confidence_threshold = 0.5
```

### 参数说明

- **confidence_threshold**: 置信度阈值，取值范围 0.0 - 1.0
  - `0.0`: 不过滤任何违规项（保留所有结果）
  - `0.5`: 过滤掉置信度低于 50% 的违规项（推荐值）
  - `0.7`: 过滤掉置信度低于 70% 的违规项（严格模式）
  - `1.0`: 只保留 100% 置信度的违规项（极严格模式）

## LLM 输出格式要求

LLM 的输出 JSON 格式应包含 `confidence_score` 字段：

```json
{
  "_cod_draft": ["Draft Line 1 -> ... -> Conf: X.XX"],
  "summary": "审查摘要",
  "violations": [
    {
      "matched_source": "CASE_MATCH",
      "violation_details": {
        "violation_type": "违规类型",
        "original_content": "原文内容",
        "legal_basis": "法律依据",
        "analysis": "分析说明"
      },
      "suggestion": "改进建议",
      "risk_level": "高",
      "confidence_score": 0.85
    }
  ]
}
```

### confidence_score 字段说明

- **必需性**: 可选字段，如果 LLM 未提供该字段，默认值为 `1.0`（高置信度）
- **取值范围**: 0.0 - 1.0
  - `0.0 - 0.3`: 低置信度（不确定）
  - `0.3 - 0.7`: 中等置信度（可能存在）
  - `0.7 - 1.0`: 高置信度（确定存在）

## 工作流程

1. **LLM 生成结果**: LLM 对每个违规项输出 `confidence_score`
2. **置信度过滤**: 系统自动过滤掉 `confidence_score < confidence_threshold` 的违规项
3. **日志记录**: 被过滤的违规项会在日志中记录，便于调试
4. **原文对齐**: 通过过滤的违规项继续进行原文对齐和法律依据对齐
5. **返回结果**: 只返回高置信度的违规项

## 使用示例

### 示例 1: 宽松模式（保留更多结果）

```toml
confidence_threshold = 0.3
```

适用场景：
- 初步筛查，不想遗漏潜在问题
- 需要人工复核所有可能的违规项

### 示例 2: 平衡模式（推荐）

```toml
confidence_threshold = 0.5
```

适用场景：
- 日常审查工作
- 平衡准确率和召回率

### 示例 3: 严格模式（高精度）

```toml
confidence_threshold = 0.7
```

适用场景：
- 正式报告生成
- 只关注高确定性的违规项
- 减少误报

## 日志输出示例

当违规项被过滤时，会在日志中看到：

```
⚠️ 过滤低置信度违规项: confidence=0.45 < threshold=0.5
```

## 调试建议

1. **查看 LLM 原始输出**: 检查 `llm_outputs/` 目录下的文件，确认 LLM 是否正确输出了 `confidence_score`

2. **调整阈值**: 根据实际效果调整 `confidence_threshold` 值
   - 如果误报太多，提高阈值
   - 如果漏报太多，降低阈值

3. **优化提示词**: 在系统提示词中明确要求 LLM 输出置信度分数，并说明评分标准

## 注意事项

1. **默认值**: 如果 LLM 未输出 `confidence_score`，系统默认为 `1.0`，不会被过滤
2. **向后兼容**: 该功能完全向后兼容，不影响现有的审查流程
3. **性能影响**: 过滤操作在内存中进行，对性能影响极小
4. **统计信息**: 被过滤的违规项不会出现在最终结果中，但会在日志中记录

## 环境变量覆盖（可选）

如果需要在不修改配置文件的情况下临时调整阈值，可以添加环境变量支持（需要在 `config.py` 中添加相应代码）：

```bash
export CONFIDENCE_THRESHOLD=0.6
```

## 相关文件

- 配置文件: `config.toml`
- 配置类: `src/demo/config.py`
- 过滤逻辑: `src/demo/checker_flexible.py`
- LLM 输出保存: `llm_outputs/` 目录
