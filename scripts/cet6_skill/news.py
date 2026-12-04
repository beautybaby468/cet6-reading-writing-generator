"""Fetch today/yesterday hot news from free RSS sources; filter for CET-6 value."""
import hashlib
import html
import re
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

SOURCES = [
    ("ChinaNews", "https://www.chinanews.com.cn/rss/scroll-news.xml", "zh"),
    ("TheVerge", "https://www.theverge.com/rss/index.xml", "en"),
    ("XinhuaEN", "http://www.xinhuanet.com/english/rss/worldrss.xml", "en"),
]
BLACKLIST = [
    "celebrity", "scandal", "divorce", "romance", "box office", "red carpet",
    "paparazzi", "murder", "rape", "violence", "terror", "shooting", "massacre",
    "championship final", "match result", "transfer fee", "明星", "绯闻", "离婚",
    "恋情", "凶杀", "枪击", "恐怖袭击", "夺冠", "比分",
]
WHITELIST = [
    "technology", "artificial intelligence", " ai ", "education", "climate",
    "environment", "research", "university", "economy", "health", "science",
    "innovation", "google", "microsoft", "apple", "科技", "教育", "环保",
    "创新", "人工智能", "健康", "科学", "经济",
]
TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")
ATOM = "{http://www.w3.org/2005/Atom}"


def strip_html(text):
    if not text:
        return ""
    return WS_RE.sub(" ", html.unescape(TAG_RE.sub(" ", text))).strip()


def parse_date(raw):
    if not raw:
        return None
    raw = raw.strip()
    for fmt in ("%a, %d %b %Y %H:%M:%S %z", "%a, %d %b %Y %H:%M:%S %Z",
                "%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(raw, fmt)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt
        except ValueError:
            continue
    return None


def _mk(name, lang, title, summary, link, pub):
    now = datetime.now(timezone.utc)
    return {
        "title": title, "summary": summary, "url": link, "language": lang,
        "date": pub.strftime("%Y-%m-%d") if pub else now.strftime("%Y-%m-%d"),
        "_dt": pub, "source": name,
    }


def fetch_source(name, url, lang, timeout=8):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; CET6Skill/1.0)"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        root = ET.fromstring(resp.read())
    items = []
    for item in root.iter("item"):
        title = strip_html(item.findtext("title"))
        if not title:
            continue
        items.append(_mk(name, lang, title, strip_html(item.findtext("description"))[:300],
                         (item.findtext("link") or "").strip(), parse_date(item.findtext("pubDate"))))
    for item in root.iter(f"{ATOM}entry"):
        tnode = item.find(f"{ATOM}title")
        title = strip_html(tnode.text if tnode is not None else "")
        if not title:
            continue
        snode = item.find(f"{ATOM}summary")
        if snode is None:
            snode = item.find(f"{ATOM}content")
        lnode = item.find(f"{ATOM}link")
        pnode = item.find(f"{ATOM}published")
        if pnode is None:
            pnode = item.find(f"{ATOM}updated")
        items.append(_mk(name, lang, title,
                         strip_html(snode.text if snode is not None else "")[:300],
                         (lnode.get("href") if lnode is not None else "") or "",
                         parse_date(pnode.text if pnode is not None else "")))
    return items


def _score(text):
    low = " " + text.lower() + " "
    return sum(1 for kw in WHITELIST if kw in low)


def _blacklisted(text):
    low = text.lower()
    return any(kw in low for kw in BLACKLIST)


def fetch_news(max_items=8, days=1, timeout=8, verbose=False):
    """Return (items, meta). items are dicts with title/summary/url/date/source."""
    all_items, log = [], []
    for name, url, lang in SOURCES:
        try:
            got = fetch_source(name, url, lang, timeout=timeout)
            all_items.extend(got)
            log.append(f"{name}: {len(got)}")
        except Exception as exc:  # noqa: BLE001
            log.append(f"{name}: FAIL {type(exc).__name__}")
    now = datetime.now(timezone.utc)
    floor = now - timedelta(days=days)
    # Keep only non-future items inside the window (the >= floor bound already
    # excludes old news; the <= now bound excludes feeds with skewed future dates).
    recent = [it for it in all_items if it["_dt"] and floor <= it["_dt"] <= now]
    for window in (7, 365):
        if len(recent) >= 3:
            break
        wf = now - timedelta(days=window)
        recent = [it for it in all_items if it["_dt"] and wf <= it["_dt"] <= now]
    if not recent:
        recent = [it for it in all_items if it["_dt"] is None]
    seen, clean = set(), []
    for it in recent:
        blob = it["title"] + " " + it["summary"]
        if _blacklisted(blob):
            continue
        key = hashlib.md5(re.sub(r"[^a-z0-9\u4e00-\u9fff]", "", it["title"].lower()).encode()).hexdigest()
        if key in seen:
            continue
        seen.add(key)
        it["score"] = _score(blob)
        clean.append(it)
    clean.sort(key=lambda x: (x["score"], x["_dt"] or datetime.min.replace(tzinfo=timezone.utc)), reverse=True)
    out = [{k: v for k, v in it.items() if k != "_dt"} for it in clean[:max_items]]
    return out, {"fetched_at": now.isoformat(), "source_log": log, "count": len(out)}


if __name__ == "__main__":
    import json
    items, meta = fetch_news()
    print(json.dumps({"items": items, "meta": meta}, ensure_ascii=False, indent=2))
