"""SQLite store for monitoring: pipeline runs, token usage, user feedback.
The dashboard's monitoring charts read from here."""

import json
import sqlite3
import time

from app.config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY,
    ts REAL,
    jd_title TEXT,
    strategy TEXT,
    resume_prompt TEXT,
    overall_score INTEGER,
    ats_coverage REAL,
    duration_s REAL,
    input_tokens INTEGER,
    output_tokens INTEGER,
    llm_calls INTEGER,
    timings TEXT,
    result TEXT
);
CREATE TABLE IF NOT EXISTS feedback (
    run_id TEXT,
    ts REAL,
    thumbs INTEGER,          -- +1 / -1
    comment TEXT
);
"""


def _conn() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.executescript(SCHEMA)
    conn.row_factory = sqlite3.Row
    return conn


def save_run(result: dict) -> None:
    with _conn() as c:
        c.execute(
            "INSERT OR REPLACE INTO runs VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                result["run_id"],
                time.time(),
                result["jd"].get("title", ""),
                result["strategy"],
                result["resume_prompt"],
                result["match"].get("overall_score"),
                result["ats"]["coverage"],
                round(sum(result["timings"].values()), 2),
                result["usage"]["input_tokens"],
                result["usage"]["output_tokens"],
                result["usage"]["calls"],
                json.dumps(result["timings"]),
                json.dumps(result, ensure_ascii=False),
            ),
        )


def save_feedback(run_id: str, thumbs: int, comment: str = "") -> None:
    with _conn() as c:
        c.execute(
            "INSERT INTO feedback VALUES (?,?,?,?)", (run_id, time.time(), thumbs, comment)
        )


def get_run(run_id: str) -> dict | None:
    with _conn() as c:
        row = c.execute("SELECT result FROM runs WHERE run_id=?", (run_id,)).fetchone()
    return json.loads(row["result"]) if row else None


def monitoring_data() -> dict:
    """Everything the monitoring view charts need, in one call."""
    with _conn() as c:
        runs = [dict(r) for r in c.execute("SELECT * FROM runs ORDER BY ts").fetchall()]
        fb = [dict(r) for r in c.execute("SELECT * FROM feedback ORDER BY ts").fetchall()]
    for r in runs:
        r["timings"] = json.loads(r["timings"] or "{}")
        r.pop("result", None)
    return {"runs": runs, "feedback": fb}
