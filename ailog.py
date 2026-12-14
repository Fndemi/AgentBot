"""A log of every AI call (classifier.chat): when, for what (labels, openers, proposal...),
which model, the tokens it used and how long it took, and the error if it failed. Groq's free
tier limits tokens per model per minute and per day, so this shows where they go:
`python main.py ai-usage`. Logging never stops an AI call: a failure to write it is ignored."""
from datetime import datetime, time as dtime, timezone

import db

SCHEMA = """
CREATE TABLE IF NOT EXISTS ai_calls (
    id INTEGER PRIMARY KEY,
    at TEXT,                 -- UTC, "YYYY-MM-DD HH:MM:SS"
    feature TEXT,            -- labels, openers, opener check, names, niche check, proposal, proposal email ...
    model TEXT,
    prompt_tokens INTEGER,
    completion_tokens INTEGER,
    total_tokens INTEGER,
    seconds REAL,
    error TEXT               -- empty when the call worked
);
CREATE INDEX IF NOT EXISTS idx_ai_calls_at ON ai_calls(at);
"""
_ready = set()


def _ensure(c):
    import config
    key = config.DATABASE_URL or config.DB_PATH
    if key not in _ready:
        c.executescript(SCHEMA)
        _ready.add(key)


def _int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def record(feature, model, usage, seconds, error=None):
    """Log one AI call. Never raises."""
    try:
        prompt, completion = _int(usage.get("prompt_tokens")), _int(usage.get("completion_tokens"))
        total = _int(usage.get("total_tokens"))
        if total is None and (prompt is not None or completion is not None):
            total = (prompt or 0) + (completion or 0)
        err = "" if error is None else f"{type(error).__name__}: {error}"[:300]
        with db.conn() as c:
            _ensure(c)
            c.execute("INSERT INTO ai_calls (at, feature, model, prompt_tokens, completion_tokens, total_tokens, seconds, error)"
                      " VALUES (?,?,?,?,?,?,?,?)",
                      (datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"), feature or "other", model or "",
                       prompt, completion, total, round(float(seconds), 2), err))
    except Exception:
        pass


def start_of_today():
    """The start of today in Nairobi, as a UTC time string like the log's."""
    import rotation
    local = datetime.combine(rotation.today(), dtime(0, 0), tzinfo=rotation.NAIROBI)
    return local.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def usage(since=None):
    """Calls since `since` (default: the start of today in Nairobi), by model and feature."""
    since = since or start_of_today()
    with db.conn() as c:
        _ensure(c)
        rows = c.execute("""SELECT model, feature, COUNT(*) AS calls,
                                   SUM(CASE WHEN COALESCE(error, '') != '' THEN 1 ELSE 0 END) AS failed,
                                   COALESCE(SUM(prompt_tokens), 0) AS prompt_tokens,
                                   COALESCE(SUM(completion_tokens), 0) AS completion_tokens,
                                   COALESCE(SUM(total_tokens), 0) AS total_tokens,
                                   AVG(seconds) AS seconds
                            FROM ai_calls WHERE at >= ? GROUP BY model, feature ORDER BY model, feature""",
                         (since,)).fetchall()
    return [dict(r) for r in rows]


def report(since=None):
    """The text `python main.py ai-usage` prints."""
    rows = usage(since)
    if not rows:
        return "No AI calls today."
    lines = [f"AI calls today (Nairobi time), by model and feature:",
             f"  {'model':28} {'feature':16} {'calls':>5} {'failed':>6} {'prompt':>8} {'written':>8} {'tokens':>8} {'avg s':>6}"]
    by_model = {}
    for r in rows:
        lines.append(f"  {r['model'][:28]:28} {r['feature'][:16]:16} {r['calls']:>5} {r['failed']:>6} "
                     f"{r['prompt_tokens']:>8} {r['completion_tokens']:>8} {r['total_tokens']:>8} {(r['seconds'] or 0):>6.1f}")
        m = by_model.setdefault(r["model"], [0, 0])
        m[0] += r["calls"]
        m[1] += r["total_tokens"]
    lines.append("Per model:")
    for model, (calls, tokens) in by_model.items():
        lines.append(f"  {model:28} {calls:>5} calls {tokens:>9} tokens")
    return "\n".join(lines)
