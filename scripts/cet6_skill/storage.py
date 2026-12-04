"""Persist validated ExamDTO into SQLite.

This is a SQLite schema (AUTOINCREMENT, PRAGMA, `?` placeholders). For MySQL /
cloud DB migration, swap the connection layer and placeholder style; see README.
"""
import hashlib
import json
import os
import sqlite3
from datetime import datetime, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS exams (
    exam_id TEXT PRIMARY KEY, task_type TEXT NOT NULL, topic TEXT, topic_source TEXT,
    source_title TEXT, source_summary TEXT, source_url TEXT, source_date TEXT,
    article_title TEXT, article_text TEXT, article_wc INTEGER,
    writing_prompt TEXT, model_essay TEXT, essay_wc INTEGER,
    validation TEXT, paper_json TEXT, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS questions (
    id INTEGER PRIMARY KEY AUTOINCREMENT, exam_id TEXT NOT NULL, seq INTEGER NOT NULL,
    passage_no INTEGER DEFAULT 1, q_type TEXT NOT NULL, stem TEXT NOT NULL,
    options TEXT NOT NULL, answer TEXT NOT NULL, explanation TEXT, evidence TEXT,
    FOREIGN KEY (exam_id) REFERENCES exams(exam_id)
);
CREATE INDEX IF NOT EXISTS idx_questions_exam ON questions(exam_id);
CREATE INDEX IF NOT EXISTS idx_exams_created ON exams(created_at);
CREATE TABLE IF NOT EXISTS source_news (
    news_id TEXT PRIMARY KEY, title TEXT, summary TEXT, url TEXT, date TEXT, fetched_at TEXT
);
"""


def make_exam_id(dto):
    """Content-addressed ID: same exam content yields the same ID regardless of when generated.

    Volatile fields (timestamps, attempt, validation report) are excluded so retries
    and repeat runs deduplicate correctly.
    """
    payload = json.loads(json.dumps(dto, ensure_ascii=False, sort_keys=True, default=str))
    payload.pop("validation", None)
    meta = payload.get("meta") or {}
    for volatile in ("generated_at", "attempt"):
        meta.pop(volatile, None)
    seed = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    return "EX-" + hashlib.sha1(seed.encode("utf-8")).hexdigest()[:16]


def connect(db_path):
    if db_path != ":memory:":
        os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.executescript(SCHEMA)
    cols = [r[1] for r in conn.execute("PRAGMA table_info(exams)")]
    if "paper_json" not in cols:
        conn.execute("ALTER TABLE exams ADD COLUMN paper_json TEXT")
    qcols = [r[1] for r in conn.execute("PRAGMA table_info(questions)")]
    if "passage_no" not in qcols:
        conn.execute("ALTER TABLE questions ADD COLUMN passage_no INTEGER DEFAULT 1")
    conn.commit()
    return conn


def store(dto, db_path, force=False):
    """Store a validated DTO. Returns {ok, exam_id, ...}."""
    val = dto.get("validation") or {}
    if val.get("status") == "fail":
        return {"ok": False, "error": "refusing to store a DTO with validation.status=fail"}
    exam_id = make_exam_id(dto)
    meta = dto.get("meta", {})
    src_list = meta.get("hot_topics") or []
    source = src_list[0] if src_list else (meta.get("source") or {})
    ak = dto.get("answer_key") or {}
    wr = dto.get("writing") or {}

    rows = []
    ak_cr = ak.get("careful_reading") or []
    for pi, passage in enumerate(dto.get("careful_reading", [])):
        for qi, q in enumerate(passage.get("questions", [])):
            merged = dict(q)
            ans = ak_cr[pi][qi] if pi < len(ak_cr) and qi < len(ak_cr[pi]) else {}
            merged["answer"] = ans.get("answer")
            merged["explanation"] = ans.get("explanation")
            merged["evidence"] = ans.get("evidence")
            rows.append((pi + 1, merged))

    conn = connect(db_path)
    try:
        cur = conn.cursor()
        exists = cur.execute("SELECT 1 FROM exams WHERE exam_id=?", (exam_id,)).fetchone()
        if exists and not force:
            return {"ok": False, "error": "exam_id exists; use force=True to upsert", "exam_id": exam_id}
        if exists and force:
            cur.execute("DELETE FROM questions WHERE exam_id=?", (exam_id,))
        cur.execute(
            """INSERT OR REPLACE INTO exams
               (exam_id,task_type,topic,topic_source,source_title,source_summary,source_url,source_date,
                article_title,article_text,article_wc,writing_prompt,model_essay,essay_wc,
                validation,paper_json,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (exam_id, meta.get("task_type"), meta.get("topic"), meta.get("topic_source"),
             source.get("title"), source.get("summary"), source.get("url"), source.get("date"),
             None, None, None, wr.get("direction"), ak.get("writing_reference"),
             ak.get("writing_word_count"), json.dumps(val, ensure_ascii=False),
             json.dumps(dto, ensure_ascii=False),
             meta.get("generated_at") or datetime.now(timezone.utc).isoformat()),
        )
        for passage_no, q in rows:
            cur.execute(
                "INSERT INTO questions (exam_id,seq,passage_no,q_type,stem,options,answer,explanation,evidence) "
                "VALUES (?,?,?,?,?,?,?,?,?)",
                (exam_id, q.get("id"), passage_no, q.get("type"), q.get("stem"),
                 json.dumps(q.get("options", {}), ensure_ascii=False), q.get("answer"),
                 q.get("explanation"), q.get("evidence")),
            )
        conn.commit()
        return {"ok": True, "exam_id": exam_id, "questions": len(rows), "db": db_path}
    finally:
        conn.close()


def status(db_path):
    if not os.path.exists(db_path):
        return {"db": db_path, "exists": False}
    conn = sqlite3.connect(db_path)
    try:
        totals = {
            "exams": conn.execute("SELECT COUNT(*) FROM exams").fetchone()[0],
            "questions": conn.execute("SELECT COUNT(*) FROM questions").fetchone()[0],
        }
        recent = [{"exam_id": r[0], "topic": r[1], "created_at": r[2]} for r in
                  conn.execute("SELECT exam_id,topic,created_at FROM exams ORDER BY created_at DESC LIMIT 5")]
        return {"db": db_path, "exists": True, **totals, "recent": recent}
    finally:
        conn.close()
