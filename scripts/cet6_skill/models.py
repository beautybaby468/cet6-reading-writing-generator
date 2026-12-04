"""ExamDTO data-contract helpers.

The contract is deliberately dictionary-based (rather than rigid classes) so the
LLM can be wired in directly. `make_blank_dto` creates the skeleton; section
objects must never carry answer-class fields -- see validator.ANTI_LEAK rules.
"""
from datetime import datetime, timezone
from typing import Any, Dict, List


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def make_blank_dto(
    paper_title: str,
    topic: str,
    topic_source: str,
    hot_topics: List[Dict[str, str]],
    first_hot: Dict[str, str] | None = None,
    attempt: int = 1,
) -> Dict[str, Any]:
    """Create a new ExamDTO skeleton with complete answer_key structure."""
    return {
        "meta": {
            "paper_title": paper_title,
            "task_type": "full_paper",
            "topic": topic,
            "topic_source": topic_source,
            "hot_topics": hot_topics,
            "source": first_hot or {},
            "generated_at": now_iso(),
            "attempt": attempt,
        },
        "word_bank": {},
        "skimming": {},
        "careful_reading": [],
        "translation": {},
        "writing": {},
        "answer_key": {
            "word_bank": [],
            "word_bank_notes": [],
            "skimming": [],
            "skimming_notes": [],
            "careful_reading": [],
            "translation_reference": "",
            "translation_key_expressions": [],
            "writing_reference": "",
            "writing_word_count": 0,
            "writing_highlights": [],
        },
    }


SECTION_ORDER = ["word_bank", "skimming", "careful_reading", "translation", "writing"]
SECTION_TITLES = {
    "word_bank": "Part I 选词填空（15 选 10）",
    "skimming": "Part II 长篇阅读（段落信息匹配）",
    "careful_reading": "Part III 仔细阅读（2 篇 × 5 题）",
    "translation": "Part IV 翻译（汉译英）",
    "writing": "Part V 写作",
}
