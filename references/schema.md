# ExamDTO 数据契约（完整六级模拟卷版）

本文件定义流水线在阶段之间传递的唯一结构化数据格式 `ExamDTO`。所有脚本、Prompt 与返回值都必须遵守此契约。字段缺失或类型错误会在「结构化校验」阶段被拦截。

一套完整的六级模拟卷（不含听力，按用户需求）包含五个板块：

1. **选词填空**（词汇理解，15 选 10）
2. **长篇阅读**（段落信息匹配）
3. **仔细阅读**（2 篇，每篇 5 题）
4. **翻译**（段落汉译英）
5. **写作**（短文写作）

> **铁律：答案只能存在于 `answer_key`。** 题目对象（word_bank / skimming / careful_reading / translation / writing）
> 一律不得包含 `answer`、`explanation`、`evidence`、`reference`、`model_essay` 等答案类字段。
> 这样从数据结构上杜绝答案泄露到题目下方。校验脚本会检查题目对象不含答案字段，发现即判失败。
> 呈现时由 `scripts/cet6_skill/renderer.py` 统一把 `answer_key` 放到整卷末尾。

## 顶层结构

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `meta` | object | 是 | 任务元数据与题源信息 |
| `word_bank` | object | 是 | 选词填空（15 选 10） |
| `skimming` | object | 是 | 长篇阅读段落匹配 |
| `careful_reading` | array[object] | 是 | 两篇仔细阅读，每篇 5 题 |
| `translation` | object | 是 | 汉译英翻译 |
| `writing` | object | 是 | 写作题与范文 |
| `answer_key` | object | 是 | 全部答案与解析（呈现时后置） |
| `validation` | object | 否 | 校验报告，由校验脚本回填 |

## meta

| 字段 | 类型 | 必填 | 约束 |
|---|---|---|---|
| `paper_title` | string | 是 | 试卷标题，如「2026 年 11 月 26 日六级模拟卷」 |
| `task_type` | string | 是 | 固定 `full_paper` |
| `topic` | string | 是 | 本期热点话题标签 |
| `topic_source` | string | 是 | `hot_news` / `user` |
| `hot_topics` | array[object] | 是 | 采用的当日/前日热点，每项 {title, summary, url, date} |
| `generated_at` | string | 是 | ISO 8601 时间 |
| `attempt` | integer | 是 | 生成尝试次数，从 1 开始 |

## word_bank（选词填空，15 选 10）

| 字段 | 类型 | 约束 |
|---|---|---|
| `passage` | string | 英文短文，200-260 词，挖 10 个空，空用 `{{1}}`…`{{10}}` 标记 |
| `word_count` | integer | passage 实际词数（含选项词不计入），与统计一致 |
| `options` | array[string] | **严格 15 个**英文单词/短语，字母顺序排列，含 5 个干扰项 |

答案在 `answer_key.word_bank`，为长度 10 的数组，元素为选项字母 A-O 之一。

## skimming（长篇阅读段落匹配）

| 字段 | 类型 | 约束 |
|---|---|---|
| `passage_title` | string | 文章标题 |
| `paragraphs` | array[object] | **严格 10 段**，每段 {label: "A".."J", text: 英文段落, main_idea: 中文段意} |
| `statements` | array[object] | **严格 10 条**匹配句，每条 {id:1..10, text: 英文陈述} |

答案在 `answer_key.skimming`，为长度 10 的数组，元素为段落字母 A-J。

## careful_reading（两篇仔细阅读）

数组**严格 2 项**，每项：

| 字段 | 类型 | 约束 |
|---|---|---|
| `passage_title` | string | 文章标题 |
| `passage` | string | 英文文章，300-420 词 |
| `word_count` | integer | 实际词数 |
| `questions` | array[object] | **严格 5 题** |

每题 question（**严禁包含答案类字段**）：

| 字段 | 类型 | 约束 |
|---|---|---|
| `id` | integer | 1-5 |
| `type` | string | `main_idea`/`detail`/`inference`/`vocab`（两篇合计 1 主旨、6 细节、2 推断、1 词义即可，单篇内自由） |
| `stem` | string | 英文题干 |
| `options` | object | **严格 A/B/C/D** 四键，值非空 |

对应答案、解析、定位句只写在 `answer_key.careful_reading[篇号-1][题号-1]`。

## translation（段落汉译英）

| 字段 | 类型 | 约束 |
|---|---|---|
| `direction` | string | 题面说明 |
| `chinese` | string | 中文段落，140-160 汉字，题材贴合热点/预测（如科技+传统文化融合） |

参考英译与关键表达只写在 `answer_key.translation_reference` / `answer_key.translation_key_expressions`，题目对象不得包含 `reference` 或 `key_expressions`。

## writing（短文写作）

| 字段 | 类型 | 约束 |
|---|---|---|
| `direction` | string | 题面（含 150-200 词要求） |
| `prediction_source` | string | 命题参考的**当期联网检索**预测方向来源（含机构名、检索日期与链接） |

范文、词数、亮点只写在 `answer_key.writing_reference` / `answer_key.writing_highlights` / `answer_key.writing_word_count`，题目对象不得包含 `model_essay` 或 `word_count`。

## answer_key（答案统一后置）

| 字段 | 类型 | 约束 |
|---|---|---|
| `word_bank` | array[string] | 长度 10，元素 A-O |
| `word_bank_notes` | array[string] | 10 条中文简析 |
| `skimming` | array[string] | 长度 10，元素 A-J |
| `skimming_notes` | array[string] | 10 条对应说明 |
| `careful_reading` | array[array[object]] | 2 篇 × 每篇 5 个 {id, answer, explanation, evidence}；evidence 须为对应 passage 中的原句 |
| `translation_reference` | string | 参考英译 |
| `translation_key_expressions` | array[string] | 至少 5 个关键表达（中英对照） |
| `writing_reference` | string | 高分范文（150-200 词） |
| `writing_word_count` | integer | 范文实际词数 |
| `writing_highlights` | array[string] | 至少 3 个亮点 |

`answer_key` 是全卷唯一的答案来源，渲染脚本只从这里取答案。

## validation（由校验脚本回填）

| 字段 | 类型 | 说明 |
|---|---|---|
| `status` | string | `pass` / `fail` |
| `errors` | array[string] | 致命错误 |
| `warnings` | array[string] | 非致命提示 |
| `checked_at` | string | 校验时间 |

## 题量速查（校验脚本据此判定）

- 选词填空：options 15 个、空 10 个、答案 10 个（A-O）
- 段落匹配：10 段（A-J）、10 条陈述、答案 10 个（A-J）
- 仔细阅读：2 篇 × 5 题 = 10 题，每题 A-D
- 翻译：1 段
- 写作：1 篇
- 合计客观题答案：10 + 10 + 10 = 30 个

## 与 MySQL/云数据库的映射（迁移参考）

- `exams` 表 ← `meta` + 各板块文章 + `translation` + `writing`
- `questions` 表 ← `careful_reading` 的 10 题（options 存 JSON）
- `answer_keys` 表 ← `answer_key`（整卷 JSON 文本）
- `word_bank` / `skimming` 的答案分别以 JSON 数组文本存储
- 主键 `exam_id` 由 `generated_at` 哈希生成，保证幂等
