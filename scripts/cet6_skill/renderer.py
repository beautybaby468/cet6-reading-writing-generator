"""Render a validated ExamDTO to Markdown with ALL answers collected at the END."""
from typing import Any, Dict


def render(dto: Dict[str, Any]) -> str:
    meta, ak = dto["meta"], dto["answer_key"]
    wb, sk, cr = dto["word_bank"], dto["skimming"], dto["careful_reading"]
    tr, wr = dto["translation"], dto["writing"]
    L = []
    add = L.append

    add(f"# {meta['paper_title']}")
    add("")
    add("> **题源（当日/前日热点）**")
    for h in meta["hot_topics"]:
        if h.get("url"):
            add(f"> - [{h['title']}]({h['url']})（{h['date']}）")
        else:
            add(f"> - {h['title']}（{h['date']}）")
    add("")
    add("> 本卷为依据真实热点原创的六级模拟题。题目部分不含任何答案，"
        "所有答案与解析统一置于文末。建议用时：阅读 40 分钟 + 写译 50 分钟。")
    add("")
    add("---")
    add("")

    # Part I
    add("## Part I 选词填空（15 选 10）")
    add("")
    add("Directions: There is a passage with ten blanks. Select one word for each blank from the word bank.")
    add("")
    passage = wb["passage"]
    for i in range(1, 11):
        passage = passage.replace("{{%d}}" % i, f" **({i})** ")
    add(passage)
    add("")
    add("**Word Bank**")
    add("")
    opts = wb["options"]
    for i in range(0, 15, 5):
        add("　　".join(f"{chr(65 + j)}. {opts[j]}" for j in range(i, min(i + 5, 15))))
        add("")
    add("---")
    add("")

    # Part II
    add("## Part II 长篇阅读（段落信息匹配）")
    add("")
    add(f"### {sk['passage_title']}")
    add("")
    for p in sk["paragraphs"]:
        add(f"**[{p['label']}]** {p['text']}")
        add("")
    add("**Statements**")
    add("")
    for s in sk["statements"]:
        add(f"{s['id']}. {s['text']}")
        add("")
    add("---")
    add("")

    # Part III
    add("## Part III 仔细阅读（2 篇 × 5 题）")
    add("")
    for pi, p in enumerate(cr, 1):
        add(f"### Passage {pi}　{p['passage_title']}")
        add("")
        add(p["passage"])
        add("")
        for q in p["questions"]:
            add(f"{q['id']}. {q['stem']}")
            for k in "ABCD":
                add(f"   {k}. {q['options'][k]}")
            add("")
    add("---")
    add("")

    # Part IV
    add("## Part IV 翻译（汉译英）")
    add("")
    add(tr["direction"])
    add("")
    add(tr["chinese"])
    add("")
    add("---")
    add("")

    # Part V
    add("## Part V 写作")
    add("")
    add(wr["direction"])
    add("")
    add("---")
    add("")

    # ===== ANSWER BLOCK (only at the very end) =====
    add("# 参考答案与解析（全卷末尾）")
    add("")
    add("## Part I 选词填空答案")
    add("")
    add("　".join(f"{i}.{ak['word_bank'][i - 1]}" for i in range(1, 11)))
    add("")
    for i, note in enumerate(ak["word_bank_notes"], 1):
        add(f"{i}. {note}")
    add("")
    add("## Part II 长篇阅读答案")
    add("")
    add("　".join(f"{i}.{ak['skimming'][i - 1]}" for i in range(1, 11)))
    add("")
    for i, note in enumerate(ak["skimming_notes"], 1):
        add(f"{i}. {note}")
    add("")
    add("## Part III 仔细阅读答案与解析")
    add("")
    for pi, arr in enumerate(ak["careful_reading"], 1):
        add(f"**Passage {pi}**")
        for item in arr:
            add(f"{item['id']}. **{item['answer']}**　{item['explanation']}")
            add(f"   定位句：{item['evidence']}")
        add("")
    add("## Part IV 翻译参考译文")
    add("")
    add(ak["translation_reference"])
    add("")
    add("**关键表达**")
    for e in ak["translation_key_expressions"]:
        add(f"- {e}")
    add("")
    add("## Part V 写作范文与亮点")
    add("")
    add(ak["writing_reference"])
    add("")
    add("**亮点**")
    for h in ak["writing_highlights"]:
        add(f"- {h}")
    add("")
    add(f"> 命题参考：{wr['prediction_source']}")
    return "\n".join(L)
