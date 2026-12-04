---
name: cet6-reading-writing-generator
description: Generate a complete CET-6 mock paper from today's or yesterday's real hot news with all answers at the end. Use when a user asks for 六级模拟卷, 今天的六级阅读写作, 出一套六级题（选词填空/段落匹配/仔细阅读/翻译/写作）, or any CET-6 practice request. Delegates to scripts/run.py for news fetching, prediction search, five-section generation, strict validation, SQLite persistence and answers-at-the-end rendering.
---

# CET-6 Reading & Writing Generator

## 入口依赖（Entry dependency）

SKILL.md 是本 Skill 的**唯一入口与说明页**，它本身不生成任何内容。所有能力都通过
`scripts/run.py` 调用随包附带的 `cet6_skill` Python 包完成。

**禁止手写试卷内容或手工摆放答案** —— 必须调用入口脚本，由 `renderer.py` 统一渲染。

```bash
PY="C:/Users/LENOVO/.workbuddy/binaries/python/versions/3.13.12/python.exe"
SKILL="C:/Users/LENOVO/.workbuddy/skills/cet6-reading-writing-generator"
cd "$SKILL"
"$PY" scripts/run.py --help
```

若上面的 Python 路径不存在，改用 `python` 或 `python3`。`manifest.yaml` 记录了版本、运行时与环境变量。

## 参数解析

| 参数 | 取值 | 说明 |
|---|---|---|
| `topic_source` | `hot_news`（默认）/ `user` | 用户指定了话题就用 `user`，跳过热点抓取 |
| `topic` | 字符串 | 用户给定话题，如「人工智能」 |
| `prediction` | 字符串 | 可覆盖自动检索到的机构预测方向 |
| `force` | 开关 | 同内容重复生成时允许覆盖入库 |

默认一次产出完整五板块：**选词填空 15选10 / 长篇阅读段落匹配 / 仔细阅读 2篇×5题 / 汉译英 / 短文写作**。
用户明确只要某一项时，仍按整套生成，呈现时摘出对应部分。

## 执行

热点驱动（默认）：

```bash
"$PY" scripts/run.py generate --topic-source hot_news --out ./output --quiet
```

用户指定话题：

```bash
"$PY" scripts/run.py generate --topic-source user --topic "人工智能与教育" --out ./output --quiet
```

输出：`output/exam.json`（完整 ExamDTO）、`output/paper.md`（题目在前、答案在末尾）、
数据库 `data/exams.db`。`--quiet` 让 stdout 只返回 JSON 摘要，完整试卷从文件读取并呈现给用户。

### 真实生成需要的环境

默认调用 OpenAI 兼容接口，可用 DeepSeek / 通义 / 本地 vLLM：

```bash
set CET6_LLM_PROVIDER=openai
set CET6_LLM_BASE_URL=https://api.openai.com/v1
set CET6_LLM_API_KEY=sk-...
set CET6_LLM_MODEL=gpt-4o-mini
```

无 API Key 时可用离线演示：`CET6_LLM_PROVIDER=mock`（使用 `assets/demo_exam.json`，全链路可跑通）。

## 流水线（脚本内部自动完成）

1. **触发与解析** — CLI 或 HTTP `POST /generate` 解析参数。
2. **数据获取** — `news.py` 抓免费 RSS，只取当日/前日，黑名单过滤娱乐、负面、敏感新闻，白名单加权。
3. **内容生成** — `prompts.py` + `llm.py` + `generator.py` 串行生成五板块；联网检索当期机构预测方向（不写死清单），失败则注明仅依据热点原创。
4. **结构化校验** — `validator.py` 清洗 LLM 输出，校验题数、A/B/C/D 选项、答案合法性、原文定位句、词数区间，并强制「答案防泄露」；失败自动重试最多 3 次。
5. **持久化与返回** — `storage.py` 写入 SQLite（ExamDTO 内容哈希幂等），`renderer.py` 渲染答案后置的 Markdown。

## 硬规则

1. **答案只能在 `answer_key`**：题目对象严禁 `answer` / `explanation` / `evidence` / `reference` / `model_essay` 等字段，校验器会拒绝任何泄漏。
2. **答案统一后置**：`renderer.py` 是唯一渲染器，答案块永远在整卷末尾，不得出现在题目下方。
3. **热点时效**：默认只取当日+前日真实新闻；抓取失败显式标注，不用过期新闻冒充。
4. **预测动态检索**：不复制任何机构题目，只参考当期公开话题方向，题目与文章必须原创。

## 其他命令

```bash
"$PY" scripts/run.py validate --in exam.json --out exam_validated.json
"$PY" scripts/run.py store --in exam_validated.json [--force]
"$PY" scripts/run.py render --in exam_validated.json --out paper.md
"$PY" scripts/run.py status
"$PY" scripts/run.py config
"$PY" scripts/run.py serve --port 8080
```

HTTP：`GET /health`、`GET /status`、`POST /generate`、`POST /validate`。

## 异常处理

| 情况 | 处理 |
|---|---|
| 无当日/前日新闻 | 放宽窗口或联网兜底，并在卷首标注 |
| 预测检索失败 | 仅依据热点原创，`prediction_source` 注明 |
| 校验失败（含答案泄漏） | 自动带错误重试，最多 3 次 |
| 3 次仍失败 | 报告错误，不入库、不渲染 |
| 同内容重复生成 | 内容哈希命中，默认拒绝；`--force` 覆盖 |

## 资源

- `scripts/run.py` — 唯一执行入口
- `scripts/cet6_skill/` — Python 实现（生成、校验、存储、渲染、HTTP）
- `scripts/tests/` — 22 项单元与集成测试
- `references/schema.md` — ExamDTO 数据契约与答案后置规则
- `references/prompts.md` — 五板块 Prompt 策略
- `references/news_sources.md` — 免费新闻源与过滤规则
- `references/prediction_sources.md` — 机构预测动态检索模板
- `assets/demo_exam.json` — 离线演示用样例卷
- `data/exams.db` — 运行时数据库（自动创建，可安全删除）
