# 新闻源与题源过滤规则

本文件定义「数据获取阶段」的免费新闻源清单、抓取策略与过滤规则。对应实现为 `scripts/cet6_skill/news.py`，由入口 `scripts/run.py generate` 调用。

## 免费新闻源（无需 API Key）

脚本按下表顺序尝试，取第一个成功返回 ≥3 条有效新闻的源。全部失败时退出码为 2，触发主控用联网搜索兜底。

| 优先级 | 名称 | URL | 语言 | 说明 |
|---|---|---|---|---|
| 1 | 中国日报英文版 | `https://www.chinadaily.com.cn/rss/world.xml` | en | 国内视角，题材端正，稳定 |
| 2 | China Daily 科技 | `https://www.chinadaily.com.cn/rss/tech.xml` | en | 科技教育类，适合六级 |
| 3 | BBC World | `https://feeds.bbci.co.uk/news/world/rss.xml` | en | 国际综合，需过滤敏感项 |
| 4 | BBC Technology | `https://feeds.bbci.co.uk/news/technology/rss.xml` | en | 科技类 |
| 5 | VOA Learning English | `https://learningenglish.voanews.com/api/zquyme` | en | 慢速英语，词汇友好 |
| 6 | 新华网英文 | `http://www.xinhuanet.com/english/rss/worldrss.xml` | en | 备用国内源 |

> 这些 RSS 地址可能随站点改版失效。脚本内置超时（8 秒）与失败跳过，不会因单个源卡死。执行时若发现某源长期失效，应更新本表。

## 抓取字段

对每条 RSS item 提取：

- `title`：标题
- `summary`：description 去掉 HTML 标签后的纯文本，截断到 300 字符
- `url`：link
- `date`：pubDate 解析为 `YYYY-MM-DD`；解析失败用当天日期

## 过滤规则

### 1. 时间过滤

只保留 `date` 在最近 2 天内的新闻（含当天）。若无任何新闻通过，放宽到最近 7 天；仍无则退出码 2。

### 2. 黑名单（命中任一即淘汰）

对 `title + summary` 做大小写不敏感匹配：

- 娱乐八卦：`celebrity`, `scandal`, `divorce`, `romance`, `box office`, `red carpet`, `paparazzi`, `明星`, `绯闻`, `离婚`, `恋情`
- 负面猎奇：`murder`, `rape`, `violence`, `terror`, `shooting`, `massacre`, `凶杀`, `枪击`, `恐怖袭击`
- 体育赛果：`championship final`, `match result`, `transfer fee`, `夺冠`, `比分`
- 敏感政治：由主控模型在题源筛选 Prompt 阶段二次把关（脚本不做政治关键词硬编码，避免误伤）

### 3. 白名单加权（命中则优先）

社会民生、科技、教育、环境、经济、健康：`technology`, `AI`, `artificial intelligence`, `education`, `climate`, `environment`, `research`, `university`, `economy`, `health`, `science`, `创新`, `教育`, `科技`, `环保`。命中白名单的条目排序靠前。

### 4. 去重

按 `title` 归一化（小写、去标点）去重，保留首次出现。

### 5. 输出数量

脚本最多输出 `max_items` 条（默认 5），不足则输出实际数量。exit code `0` 表示成功，`2` 表示无可用新闻需兜底。

## 联网兜底流程

当 `news.py` 抓不到当日/前日新闻，或题源筛选 Prompt 返回 `index=-1` 时：

1. 主控使用联网搜索，查询「今日 科技 教育 社会 新闻」或用户指定话题；
2. 从搜索结果中人工挑选 3-5 条符合过滤规则的新闻；
3. 按 `schema.md` 中 `source` 结构手工构造题源（url 用搜索结果链接，date 用当天）；
4. 继续执行阶段 3，不阻塞流水线。

## 自定义话题

若用户指定了明确话题（如「生成一篇关于人工智能的六级写作」），**跳过阶段 2 全部抓取与过滤**，直接把 `meta.topic_source` 设为 `user`、`source` 设为 `null`，进入阶段 3。这既省时间，也避免新闻源与用户话题冲突。
