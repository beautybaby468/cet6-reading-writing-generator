# Prompt 策略库（完整六级模拟卷版）

本文件收录「核心内容生成阶段」使用的全部 Prompt。执行时由主控模型（WorkBuddy）按阶段扮演对应角色，把占位符 `{{...}}` 替换为真实值。所有 Prompt 要求**只输出 JSON**，不得有寒暄或 Markdown 代码 fences。

**全局铁律（所有 Prompt 都必须遵守）**：题目对象里**绝不写答案**。答案、解析、定位句、参考译文、范文一律只写进 `answer_key`。这是为了满足"答案统一放卷末"的要求，校验脚本会强制检查。

## 阶段 2：题源筛选 Prompt

```
你是六级命题组的题源编辑。下面是当日/前日热点新闻（含标题、摘要、日期）：

{{news_list}}

挑选 2-3 条最适合作为六级题源的新闻，标准：
1. 科技、教育、社会、环境、经济价值；
2. 排除娱乐八卦、负面猎奇、政治敏感、体育赛果；
3. 积极或建设性，适合大学生讨论；
4. 能支撑多篇文章（选词填空、两篇仔细阅读、翻译、写作）。

只输出 JSON：
{"indices":[<选中序号列表>], "reason":"<中文，一句话>"}
```

若 `indices` 为空，用联网搜索兜底补热点。

## 阶段 3-1：选词填空 Prompt（15 选 10）

```
你是六级命题人，负责词汇理解（选词填空）部分。

题源：{{source_summary}}

要求：
1. 写一篇 200-260 词英文短文，题材贴合题源；
2. 从文中挖去 10 个词，用 {{1}}...{{10}} 标记空位，空位分布均匀；
3. 提供 15 个候选词/短语（选项 A-O，按字母顺序视为列表顺序），其中 10 个为正确答案，5 个为干扰项（词性/语义相近但不符合语境）；
4. 答案与简析**只能**写入 answer_key.word_bank 与 answer_key.word_bank_notes，不要在 passage/options 里出现答案。

只输出 JSON：
{"passage":"...含{{1}}...","word_count":<实际词数>,"options":["...15项..."]}
```

## 阶段 3-2：长篇阅读段落匹配 Prompt

```
你是六级命题人，负责长篇阅读（段落信息匹配）部分。

题源：{{source_summary}}

要求：
1. 写一篇约 900-1100 词英文文章，分为严格 10 段，标记 A-J；
2. 每段给出中文段意 main_idea；
3. 出 10 条英文陈述 statements，每条对应某一段的细节/观点（用同义改写，不得照抄原句），打乱顺序；
4. 答案为段落字母 A-J，写入 answer_key.skimming；每条配一句中文说明。

只输出 JSON：
{"passage_title":"...","paragraphs":[{"label":"A","text":"...","main_idea":"..."}...10项],"statements":[{"id":1,"text":"..."}...10项]}
```

## 阶段 3-3：仔细阅读 Prompt（2 篇 × 5 题）

```
你是六级阅读命题人，负责仔细阅读部分。基于题源写两篇不同角度的文章。

题源：{{source_summary}}

每篇：
- passage_title：标题
- passage：300-420 词英文文章
- word_count：实际词数
- questions：严格 5 题，题型含 1 主旨、2-3 细节、1-2 推断/词义

干扰项设计（每篇至少覆盖 2 种陷阱）：偷换概念、正反混淆、无中生有、以偏概全、张冠李戴。

每题**只写题干**：id(1-5)、type、stem(英文)、options(A-D 英文)。
**严禁**在 question 中写 answer/explanation/evidence——它们只能进 answer_key.careful_reading。
answer/explanation(中文，含陷阱类型)/evidence(原文定位句，逐字来自 passage) 统一写入 answer_key.careful_reading[篇号-1][题号-1]。

只输出 JSON：
{"passages":[{"passage_title":"...","passage":"...","word_count":300,"questions":[{id,type,stem,options}...5项]}, {...第二篇}]}
```

## 阶段 3-4：翻译 Prompt（汉译英）

```
你是六级翻译命题人。结合当日热点与**本次联网检索到的当期预测方向**（{{prediction_direction}}），出一段汉译英。

要求：
1. direction：题面说明；
2. chinese：140-160 汉字中文段落，题材为「传统文化+科技融合」或「社会民生+科技」，贴合题源；
3. 参考英译与关键表达**只能**写入 answer_key.translation_reference / translation.key_expressions 放在答题区之外——注意 key_expressions 属于答案侧，写入 answer_key.translation_key_expressions。

只输出题目侧 JSON：
{"direction":"...","chinese":"..."}
```

## 阶段 3-5：写作 Prompt

```
你是六级写作阅卷专家。结合当日热点与预测方向命题。

题源：{{source_summary}}
预测方向：{{prediction_direction}}
要求：
1. direction：题面，含 150-200 词要求；
2. model_essay：150-200 词英文高分范文，三段式；
3. highlights：至少 3 个亮点；
4. prediction_source：注明参考的预测机构与方向。

只输出 JSON：
{"direction":"...","model_essay":"...","word_count":<实际>,"highlights":[...],"prediction_source":"..."}
```

## 阶段 2.5：当期预测方向检索（联网，动态）

**不要使用任何写死在 Skill 文件里的历史预测清单。** 每次生成前按 `references/prediction_sources.md` 联网检索当期方向：

- 用 WebSearch 查「{当前年月} 六级 写作 翻译 预测 新东方 王江涛」等，取近 3 个月结果；
- 归纳 2-4 个共性话题方向 + 核心立场；
- 记录机构名、考期、检索日期、URL，供写作/翻译命题和 `writing.prediction_source` 使用；
- 检索失败则只用热点命题，并在 `prediction_source` 注明「联网检索失败，本期仅依据热点原创」。

## 阶段 3-6：answer_key 汇总

把上面各阶段生成的答案统一汇总进 `answer_key`。**题目对象里没有任何答案字段**，答案只存在于 answer_key；渲染器 `scripts/cet6_skill/renderer.py`（入口 `scripts/run.py render`）保证答案统一出现在整卷末尾。

## 输出清洗约定

大模型常在 JSON 外包一层 ```json 代码块或添加前后说明。`scripts/cet6_skill/validator.py` 内置清洗：

1. 若含 ```json 代码块，优先提取其中内容；
2. 否则用大括号配对法提取第一个完整 JSON 对象；
3. `json.loads` 失败即判为幻觉，触发重试。

## 预测方向说明

预测方向随考期变化，本 Skill 不内嵌任何历史清单。检索模板、权威来源与使用规则见 `references/prediction_sources.md`。预测只作话题参考，题目与文章必须原创。
