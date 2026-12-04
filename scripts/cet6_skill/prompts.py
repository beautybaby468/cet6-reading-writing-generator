"""Prompt templates for the five generation stages.

Every prompt demands JSON-only output and enforces the global rule that question
objects never contain answers -- answers belong exclusively in `answer_key`.
"""
import json

GLOBAL_RULE = (
    "全局铁律：题目对象（word_bank / skimming / careful_reading / translation / writing）"
    "严禁包含 answer / explanation / evidence / reference / model_essay / highlights / "
    "key_expressions 等答案类字段；所有答案、解析、定位句、参考译文、范文只能写进 "
    "answer_key。只输出一个 JSON 对象，不要代码块围栏，不要寒暄。"
)

SOURCE_SELECT = """你是六级命题组的题源编辑。下面是当日/前日热点新闻（JSON）：
{news_json}
挑选 2-3 条最适合作为六级题源的新闻，标准：
1. 科技、教育、社会、环境、经济价值；2. 排除娱乐八卦、负面猎奇、政治敏感、体育赛果；
3. 积极或建设性，适合大学生讨论；4. 能支撑多篇文章（选词填空、两篇仔细阅读、翻译、写作）。
{GLOBAL_RULE}
只输出 JSON：{{"indices":[选中序号列表],"reason":"中文一句话理由"}}"""

WORD_BANK = """你是六级命题人，负责词汇理解（选词填空）。题源摘要：{source_summary}
要求：
1. 200-260 词英文短文，题材贴合题源；
2. 挖去 10 个词，用 {{{{1}}}}...{{{{10}}}} 标记，分布均匀；
3. 15 个候选词/短语（列表顺序即 A-O），10 正确 + 5 干扰（词性/语义相近但不合语境）；
4. 每题附一句中文简析。
{GLOBAL_RULE}
只输出 JSON：{{"passage":"含空位标记的短文","word_count":实际词数,"options":["15项"],
"answers":["A-O 长度10"],"notes":["10条中文简析"]}}"""

SKIMMING = """你是六级命题人，负责长篇阅读（段落信息匹配）。题源摘要：{source_summary}
要求：
1. 约 900-1100 词英文文章，严格 10 段，标签 A-J；
2. 每段给中文段意 main_idea；
3. 10 条英文陈述 statements（同义改写，不得照抄原句），顺序打乱；
4. 每条陈述配一句中文说明，答案为段落字母 A-J。
{GLOBAL_RULE}
只输出 JSON：{{"passage_title":"标题","paragraphs":[{{"label":"A","text":"...","main_idea":"..."}} x10],
"statements":[{{"id":1,"text":"..."}} x10],"answers":["A-J 长度10"],"notes":["10条说明"]}}"""

CAREFUL_READING = """你是六级阅读命题人。基于题源写两篇不同角度文章。题源摘要：{source_summary}
每篇：
- passage_title 标题；passage 300-420 词英文；word_count 实际词数；
- questions 严格 5 题：id(1-5)、type(main_idea/detail/inference/vocab)、stem(英文)、options(A-D 英文)；
- 两篇合计 1 主旨、6 细节、2 推断、1 词义；干扰项至少覆盖 2 种陷阱（偷换概念/正反混淆/无中生有/以偏概全/张冠李戴）。
答案侧 answers：每篇 5 项 {{"id":1,"answer":"A-D","explanation":"中文含陷阱类型","evidence":"逐字来自本篇 passage 的原句"}}。
{GLOBAL_RULE}
只输出 JSON：{{"passages":[{{"passage_title","passage","word_count","questions":[5项]}}, {{第二篇}}],
"answers":[[5项],[5项]]}}"""

TRANSLATION = """你是六级翻译命题人。结合题源与当期预测方向（{prediction_direction}）出一段汉译英。
要求：
1. direction 题面说明；2. chinese 140-160 汉字，题材「传统文化+科技融合」或「社会民生+科技」，贴合题源；
3. reference 地道英译（>=80 词）；4. key_expressions 至少 5 条中英对照关键表达。
{GLOBAL_RULE}
只输出 JSON：{{"direction":"...","chinese":"...","reference":"...","key_expressions":["中:英",...]}}"""

WRITING = """你是六级写作阅卷专家。结合题源与预测方向命题。
题源摘要：{source_summary}
预测方向：{prediction_direction}
要求：
1. direction 题面（含 150-200 词要求）；2. model_essay 150-200 词三段式高分范文；
3. highlights 至少 3 个亮点；4. prediction_source 注明预测机构/方向/检索日期/链接。
{GLOBAL_RULE}
只输出 JSON：{{"direction":"...","model_essay":"...","word_count":实际词数,
"highlights":["..."],"prediction_source":"..."}}"""

RETRY_APPEND = "\n上一次校验未通过，错误如下，请严格按契约重出完整 JSON：\n{errors}"


def source_select_prompt(news: list) -> str:
    return SOURCE_SELECT.format(news_json=json.dumps(news, ensure_ascii=False), GLOBAL_RULE=GLOBAL_RULE)


def section_prompt(section: str, source_summary: str, prediction: str = "") -> str:
    # Explicit machine-readable marker; mock and test doubles should never rely on
    # fragile Chinese keyword matching in the prose body.
    prefix = f"section={section}\n"
    tpl = {
        "word_bank": WORD_BANK,
        "skimming": SKIMMING,
        "careful_reading": CAREFUL_READING,
        "translation": TRANSLATION,
        "writing": WRITING,
    }[section]
    return prefix + tpl.format(
        source_summary=source_summary,
        prediction_direction=prediction or "无联网预测结果，仅依据热点原创",
        GLOBAL_RULE=GLOBAL_RULE,
    )
