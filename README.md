# CET-6 Reading & Writing Generator

六级模拟卷生成 Skill：从当日/前日真实热点出发，生成整套六级模拟卷（不含听力），
包含选词填空、长篇阅读段落匹配、两篇仔细阅读、汉译英、短文写作五大部分，
**所有答案统一放在试卷末尾**。

本仓库是标准 Skill 目录结构，`SKILL.md` 是 WorkBuddy 使用的入口说明页，
所有实际能力由 `scripts/run.py` 调用随包的 Python 实现完成。

## 目录结构

```
cet6-reading-writing-generator/
├── SKILL.md              # 入口：触发条件、参数、执行与错误处理（给 WorkBuddy 读）
├── manifest.yaml         # 版本、运行时、环境变量、元数据
├── .gitignore            # 忽略运行时数据与缓存
├── scripts/
│   ├── run.py            # 唯一执行入口
│   ├── cet6_skill/       # Python 实现（生成 / 校验 / 存储 / 渲染 / HTTP）
│   │   └── assets/       # 离线演示用样例卷（代码相对路径依赖）
│   └── tests/            # 22 项单元与集成测试
├── references/           # 数据契约与 Prompt 策略（按需读取）
│   ├── schema.md
│   ├── prompts.md
│   ├── news_sources.md
│   └── prediction_sources.md
├── assets/               # 可复用资源
│   └── demo_exam.json
└── data/                 # 运行时生成，已在 .gitignore 中忽略
    └── exams.db
```

## 环境要求

- Python 3.9+，**仅标准库**，无需 `pip install`
- 真实生成需要一个 OpenAI 兼容的 LLM 接口；没有 API Key 时用 `mock`  provider 跑离线演示

## 上传workbuddy

将项目下载成.zip，上传到 WorkBuddy：
1.打开 WorkBuddy 客户端。
2.左侧边栏进入 专家·技能·连接器 → 技能 页签。
3.点击右上角 添加技能 → 上传技能。
4.拖拽或选择 刚下好的cet6-reading-writing-generator.zip文件。


### 1. 离线演示（无需 API Key）

```bash
CET6_LLM_PROVIDER=mock "$PY" scripts/run.py generate \
  --topic-source user --topic "人工智能与教育" --out ./data/demo
```

### 2. 真实生成

```bash
set CET6_LLM_PROVIDER=openai
set CET6_LLM_BASE_URL=https://api.openai.com/v1
set CET6_LLM_API_KEY=sk-...
set CET6_LLM_MODEL=gpt-4o-mini
"$PY" scripts/run.py generate --topic-source hot_news --out ./output
```

### 3. HTTP 服务

```bash
"$PY" scripts/run.py serve --port 8080
curl -X POST http://127.0.0.1:8080/generate \
  -H "Content-Type: application/json" \
  -d '{"topic":"气候变化","topic_source":"user"}'
```

## CLI 命令

| 命令 | 说明 |
|---|---|
| `generate` | 跑完整流水线，产出 `exam.json` 与 `paper.md` |
| `validate --in` | 校验 ExamDTO，输出带 validation 报告的 JSON |
| `store --in [--force]` | 写入 SQLite；内容哈希幂等 |
| `render --in --out` | 渲染答案后置的 Markdown |
| `status` | 查看数据库统计 |
| `config` | 查看当前生效配置 |
| `serve --host --port` | 启动 HTTP API |

## 环境变量

| 变量 | 默认值 | 说明 |
|---|---|---|
| `CET6_LLM_PROVIDER` | `openai` | `openai` 或 `mock` |
| `CET6_LLM_BASE_URL` | `https://api.openai.com/v1` | OpenAI 兼容地址 |
| `CET6_LLM_API_KEY` | 空 | API Key |
| `CET6_LLM_MODEL` | `gpt-4o-mini` | 模型名 |
| `CET6_LLM_TIMEOUT` | `120` | LLM 超时（秒） |
| `CET6_MAX_RETRIES` | `3` | 校验失败重试次数 |
| `CET6_DB_PATH` | `<skill-root>/data/exams.db` | SQLite 路径 |
| `CET6_NEWS_DAYS` | `1` | 热点窗口（1 = 当日+前日） |
| `CET6_NEWS_MAX` | `8` | 最多抓取条数 |

全部配置见 `manifest.yaml`。

## 设计约束（写进代码，不靠提示词约定）

1. **答案防泄漏**：题目对象严禁 `answer` / `explanation` / `evidence` / `reference` /
   `model_essay` 等字段，所有答案只能进 `answer_key`；`validator.py` 会直接拒绝泄漏。
2. **答案统一后置**：`renderer.py` 是唯一渲染器，答案块永远在整卷末尾。
3. **热点时效**：默认只取当日+前日真实新闻，抓不到时显式标注，不用过期新闻冒充。
4. **预测动态检索**：不写死机构预测清单，每次联网检索当期方向；失败则注明仅依据热点原创。
5. **幂等入库**：`exam_id` 由试卷内容哈希生成，同内容重复运行不会重复插入；`--force` 覆盖。

## 流水线

```
参数解析 → 抓取当日/前日热点 → 检索当期预测方向 → 五板块串行生成
        → 结构化校验（失败自动重试 ≤3 次）→ SQLite 持久化 → 答案后置渲染
```

五板块：选词填空 15 选 10、长篇阅读段落匹配、仔细阅读 2 篇 × 5 题、
段落汉译英、短文写作。

## 测试

```bash
cd scripts
"$PY" -m unittest discover -s tests -v
"$PY" -m cet6_skill.validator --self-test
```

当前共 22 项测试，覆盖校验、答案防泄漏、null 防御、幂等 ID、
mock 模式短路联网、生成、存储、渲染、HTTP 接口与全流水线。

## 安装为 WorkBuddy Skill

把整个目录放到用户级技能目录：

```
C:/Users/LENOVO/.workbuddy/skills/cet6-reading-writing-generator/
```

新开一个任务后，直接说「生成今天的六级模拟卷」或「写六级作文，话题是人工智能」即可触发。
首次运行会自动创建 `data/exams.db`。

## 与独立 Python 工程的关系

工作区里另有一份 `../cet6_skill/`，是纯 Python 工程形态的同一套代码（无 SKILL.md）。
本目录是按标准 Skill 结构组织的版本，代码同源；本目录的 `config.py` 会向上查找含
`SKILL.md` 的目录作为项目根，因此数据库落在技能根目录的 `data/` 下。
