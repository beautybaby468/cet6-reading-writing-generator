"""Content generation workflow: source selection -> five serial sections -> answer_key."""
import json
from typing import Any, Dict, List

from .config import Config
from .llm import BaseLLM, LLMError, build_llm, extract_answers
from .models import SECTION_ORDER, make_blank_dto, now_iso
from .news import fetch_news
from .prompts import RETRY_APPEND, section_prompt, source_select_prompt
from .validator import annotate, clean_to_json, validate

DEFAULT_PREDICTION = "联网检索失败，本期仅依据热点原创（检索未返回结果）"


def search_prediction(query: str, timeout: int = 8) -> str:
    """Best-effort online prediction search via a public HTML endpoint.

    No hardcoded prediction lists: on any failure we return an explicit marker.
    WorkBuddy users may also inject predictions via `prediction=...` in generate().
    """
    import urllib.parse
    import urllib.request

    url = "https://www.bing.com/search?q=" + urllib.parse.quote(query)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            html = resp.read().decode("utf-8", "ignore")
        import re
        import html as html_mod
        # Bing result headlines live in <h2>; never pass raw markup as a "prediction".
        titles = re.findall(r"<h2[^>]*>(.*?)</h2>", html, flags=re.DOTALL | re.IGNORECASE)
        cleaned = []
        for t in titles:
            text = re.sub(r"<[^>]+>", "", t)
            text = " ".join(html_mod.unescape(text).split())
            if text and text not in cleaned:
                cleaned.append(text)
        if not cleaned:
            return DEFAULT_PREDICTION
        joined = "；".join(cleaned[:5])
        return f"联网检索标题：{joined}（来源：Bing，检索日期 {now_iso()[:10]}；仅作话题参考）"
    except Exception:  # noqa: BLE001
        return DEFAULT_PREDICTION


def select_sources(llm: BaseLLM, news: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    if not news:
        return []
    try:
        raw = llm.complete(source_select_prompt(news))
        obj = clean_to_json(raw)
        indices = obj.get("indices") or []
        chosen = [news[i] for i in indices if isinstance(i, int) and 0 <= i < len(news)]
        return chosen[:3] or news[:2]
    except Exception:  # noqa: BLE001
        return news[:2]  # deterministic fallback: top scored items


def generate(
    config: Config,
    topic: str = "",
    topic_source: str = "hot_news",
    prediction: str = "",
    force: bool = False,
) -> Dict[str, Any]:
    """Run stages 1-3+validation with retry. Returns an annotated ExamDTO."""
    llm: BaseLLM = build_llm(config)
    max_retries = max(1, config.max_retries)  # guard: 0 retries would leave dto unbound
    offline = config.llm_provider == "mock"  # mock runs fully offline (no news/Bing calls)

    # Stage 1 - news (skip when user supplies a topic or when running offline)
    news, fetch_meta = [], {}
    if topic_source == "hot_news" and not topic and not offline:
        news, fetch_meta = fetch_news(max_items=config.news_max, days=config.news_days)
    chosen = select_sources(llm, news) if news else []
    if topic:
        hot_topics = [{"title": topic, "summary": topic, "url": "", "date": now_iso()[:10]}]
        source_summary = topic
    elif chosen:
        hot_topics = [{k: h.get(k, "") for k in ("title", "summary", "url", "date")} for h in chosen]
        source_summary = "；".join(h["title"] + " " + h["summary"] for h in chosen)[:800]
    else:
        hot_topics = [{"title": "联网热点抓取失败", "summary": "按用户话题原创", "url": "", "date": now_iso()[:10]}]
        source_summary = "当日热点抓取失败，按通用科技/教育话题原创"

    # Stage 2 - dynamic prediction directions (never hardcoded in code)
    if not prediction and not offline:
        prediction = search_prediction("2026 六级 写作 翻译 预测 新东方 王江涛", config.request_timeout)
    if offline:
        prediction = "离线演示模式：未联网检索预测，仅依据热点原创"

    last_errors: List[str] = []
    for attempt in range(1, max_retries + 1):
        dto = make_blank_dto(
            paper_title=f"六级模拟卷 · {now_iso()[:10]}",
            topic=topic or (hot_topics[0]["title"] if hot_topics else "六级热点"),
            topic_source=topic_source,
            hot_topics=hot_topics,
            first_hot=hot_topics[0] if hot_topics else {},
            attempt=attempt,
        )
        try:
            for section in SECTION_ORDER:
                prompt = section_prompt(section, source_summary, prediction)
                if last_errors:
                    prompt += RETRY_APPEND.format(errors="\n".join(last_errors[:12]))
                raw = llm.complete(prompt, config.temperature)
                result = clean_to_json(raw)
                extract_answers(section, result, dto)
            errors, warnings = validate(dto)
            annotate(dto, errors, warnings)
            if not errors:
                return dto
            last_errors = errors
        except (LLMError, KeyError, ValueError, TypeError) as exc:
            last_errors = [f"generation/parse error: {exc}"]
        dto["validation"] = {"status": "fail", "errors": last_errors, "warnings": [], "checked_at": now_iso()}

    annotate(dto, last_errors)
    return dto
