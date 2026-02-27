# API v1 使用说明

服务默认运行在 `http://localhost:8502`，所有接口均以 `/api/v1` 为前缀。

---

## POST /api/v1/review

对政策文本进行公平竞争审查。审查结果会自动存入数据库，每条违规项分配一个自增 `violation_id`，可用于后续标注。

### 请求体


| 字段         | 类型     | 必填  | 说明                |
| ---------- | ------ | --- | ----------------- |
| `text`     | string | 是   | 待审查的政策文本内容        |
| `model_id` | string | 否   | 指定模型 ID，不传则使用默认模型 |


```json
{
  "text": "第一条 本市企业享有以下优惠政策：本地注册企业可享受税收减免，外地企业不得享受同等待遇。",
  "model_id": "deepseek-v3.2"
}
```

### 响应体

**无违规时：**

```json
{
  "is_commercial": true,
  "analysis_result": false,
  "result_detail": []
}
```

**存在违规时：**


| 字段                | 类型    | 说明                           |
| ----------------- | ----- | ---------------------------- |
| `is_commercial`   | bool  | 是否为商业性政策                     |
| `analysis_result` | bool  | `true` = 审查通过，`false` = 存在违规 |
| `result_detail`   | array | 违规详情列表                       |


`result_detail` 每项字段：


| 字段              | 类型         | 说明                             |
| --------------- | ---------- | ------------------------------ |
| `violation_id`  | int        | 违规项 ID，用于调用标注接口                |
| `content`       | string     | 违规条款原文                         |
| `measures`      | string     | 对应法律法规出处                       |
| `analysis`      | string     | 审查分析说明                         |
| `attribution`   | string     | 修改建议                           |
| `risk_level`    | string     | 风险等级：`high` / `medium` / `low` |
| `content_start` | int | null | 违规内容在原文中的起始字符位置（去除空白后）         |
| `content_end`   | int | null | 违规内容在原文中的结束字符位置（去除空白后）         |


```json
{
  "is_commercial": true,
  "analysis_result": false,
  "result_detail": [
    {
      "violation_id": 1,
      "content": "本地注册企业可享受税收减免，外地企业不得享受同等待遇",
      "measures": "《实施办法》第十一条第五款",
      "analysis": "该条款对本地企业和外地企业实行差异化税收政策，构成地方保护。",
      "attribution": "删除对外地企业的限制性表述，改为所有市场主体平等享有同等政策。",
      "risk_level": "high",
      "content_start": 18,
      "content_end": 42
    }
  ]
}
```

### 错误码


| 状态码 | 说明           |
| --- | ------------ |
| 200 | 审查完成（含无违规情况） |
| 422 | 请求体缺少必填字段    |
| 500 | 审查过程内部错误     |


---

## POST /api/v1/mark

对审查结果中的违规项进行人工标注，更新数据库中的标签。

### 请求体


| 字段             | 类型     | 必填  | 说明                                      |
| -------------- | ------ | --- | --------------------------------------- |
| `violation_id` | int    | 是   | 违规项 ID（来自 `/review` 响应的 `violation_id`） |
| `score`        | int    | 是   | 评分：`-1` = 未确认，`0-100` = 评分              |
| `annotator`    | string | 否   | 标注人标识                                   |


```json
{
  "violation_id": 1,
  "score": 85,
  "annotator": "reviewer_01"
}
```

### 响应体


| 字段             | 类型            | 说明                              |
| -------------- | ------------- | ------------------------------- |
| `violation_id` | int           | 违规项 ID                          |
| `score`        | int           | 更新后的评分（`-1` = 未确认，`0-100` = 评分） |
| `mark_time`    | string        | 标注时间（ISO 8601 格式）               |
| `annotator`    | string | null | 标注人                             |


```json
{
  "violation_id": 1,
  "score": 85,
  "mark_time": "2026-02-27T13:42:00.123456",
  "annotator": "reviewer_01"
}
```

### 错误码


| 状态码 | 说明                   |
| --- | -------------------- |
| 200 | 标注成功                 |
| 404 | 违规项 ID 不存在           |
| 422 | 请求体字段缺失或 `label` 值无效 |


---

## 典型调用流程

```
1. POST /api/v1/review   →  获取违规列表及各项 violation_id
2. POST /api/v1/mark     →  对每条违规项进行标注
```

```bash
# 1. 审查
curl -X POST http://localhost:8502/api/v1/review \
  -H "Content-Type: application/json" \
  -d '{"text": "本地企业享受税收减免，外地企业不得享受同等待遇。"}'

# 2. 标注（使用上一步返回的 violation_id）
curl -X POST http://localhost:8502/api/v1/mark \
  -H "Content-Type: application/json" \
  -d '{"violation_id": 1, "label": "reasonable", "annotator": "reviewer_01"}'
```

---

## 提示词管理

提示词文件存放在项目根目录的 `prompts/` 下，仅支持 `.md` 格式。

### GET /api/v1/prompts/list

列出所有提示词文件。

**响应示例：**

```json
[
  {
    "filename": "system_prompt.md",
    "size": 1024,
    "updated_at": "2026-02-27T10:00:00.000000"
  }
]
```

---

### GET /api/v1/prompts/{filename}

查看指定提示词内容。

**路径参数：** `filename` — 文件名，须以 `.md` 结尾。

**响应示例：**

```json
{
  "filename": "system_prompt.md",
  "content": "你是一个公平竞争审查助手..."
}
```

**错误码：**


| 状态码 | 说明               |
| --- | ---------------- |
| 200 | 成功               |
| 404 | 文件不存在或文件名非 `.md` |


---

### POST /api/v1/prompts/create

创建新提示词文件。

**请求体：**


| 字段         | 类型     | 必填  | 说明              |
| ---------- | ------ | --- | --------------- |
| `filename` | string | 是   | 文件名，须以 `.md` 结尾 |
| `content`  | string | 是   | 提示词内容           |


```json
{
  "filename": "system_prompt_v6.md",
  "content": "# 系统提示词\n你是..."
}
```

**错误码：**


| 状态码 | 说明                    |
| --- | --------------------- |
| 201 | 创建成功                  |
| 409 | 文件已存在                 |
| 422 | 文件名不以 `.md` 结尾或缺少必填字段 |


---

### PUT /api/v1/prompts/update

更新已有提示词内容（全量覆盖）。

**请求体：**


| 字段         | 类型     | 必填  | 说明  |
| ---------- | ------ | --- | --- |
| `filename` | string | 是   | 文件名 |
| `content`  | string | 是   | 新内容 |


**错误码：**


| 状态码 | 说明    |
| --- | ----- |
| 200 | 更新成功  |
| 404 | 文件不存在 |


---

### DELETE /api/v1/prompts/delete

删除提示词文件。

**请求体：**

```json
{ "filename": "system_prompt_v6.md" }
```

**错误码：**


| 状态码 | 说明                                           |
| --- | -------------------------------------------- |
| 200 | 删除成功，返回 `{"deleted": "system_prompt_v6.md"}` |
| 404 | 文件不存在                                        |


