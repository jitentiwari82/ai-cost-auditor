import json
import sqlite3
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional


@dataclass
class UsageRecord:
    id: Optional[int]
    timestamp: str           # ISO 8601
    provider: str
    model: str
    input_tokens: int
    output_tokens: int
    total_tokens: int
    cost_usd: float
    prompt_text: str
    response_text: str
    prompt_quality_score: float  # 0-100
    prompt_issues: str           # JSON list of issue strings
    session_id: str
    tags: str                    # JSON list
    metadata: str                # JSON dict
    duration_ms: Optional[int]


_CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS usage (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp        TEXT    NOT NULL,
    provider         TEXT    NOT NULL,
    model            TEXT    NOT NULL,
    input_tokens     INTEGER NOT NULL DEFAULT 0,
    output_tokens    INTEGER NOT NULL DEFAULT 0,
    total_tokens     INTEGER NOT NULL DEFAULT 0,
    cost_usd         REAL    NOT NULL DEFAULT 0,
    prompt_text      TEXT    NOT NULL DEFAULT '',
    response_text    TEXT    NOT NULL DEFAULT '',
    prompt_quality_score REAL NOT NULL DEFAULT 0,
    prompt_issues    TEXT    NOT NULL DEFAULT '[]',
    session_id       TEXT    NOT NULL DEFAULT '',
    tags             TEXT    NOT NULL DEFAULT '[]',
    metadata         TEXT    NOT NULL DEFAULT '{}',
    duration_ms      INTEGER
);
CREATE INDEX IF NOT EXISTS idx_timestamp ON usage(timestamp);
CREATE INDEX IF NOT EXISTS idx_provider  ON usage(provider);
CREATE INDEX IF NOT EXISTS idx_model     ON usage(model);
"""


class Storage:
    def __init__(self, db_path: Optional[str] = None) -> None:
        if db_path is None:
            data_dir = Path.home() / ".ai_cost_auditor"
            data_dir.mkdir(parents=True, exist_ok=True)
            db_path = str(data_dir / "usage.db")
        self.db_path = db_path
        # Keep a persistent connection for in-memory DBs (":memory:" loses data between connections)
        self._persistent: Optional[sqlite3.Connection] = None
        if db_path == ":memory:":
            self._persistent = sqlite3.connect(":memory:", check_same_thread=False)
            self._persistent.row_factory = sqlite3.Row
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        if self._persistent is not None:
            return self._persistent
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        conn = self._connect()
        conn.executescript(_CREATE_TABLE)
        if self._persistent is None:
            conn.close()

    def log(self, record: UsageRecord) -> int:
        sql = """
        INSERT INTO usage (
            timestamp, provider, model,
            input_tokens, output_tokens, total_tokens, cost_usd,
            prompt_text, response_text,
            prompt_quality_score, prompt_issues,
            session_id, tags, metadata, duration_ms
        ) VALUES (
            :timestamp, :provider, :model,
            :input_tokens, :output_tokens, :total_tokens, :cost_usd,
            :prompt_text, :response_text,
            :prompt_quality_score, :prompt_issues,
            :session_id, :tags, :metadata, :duration_ms
        )
        """
        row = asdict(record)
        row.pop("id")
        with self._connect() as conn:
            cur = conn.execute(sql, row)
            return cur.lastrowid  # type: ignore[return-value]

    def get_records(
        self,
        days: int = 30,
        provider: Optional[str] = None,
        model: Optional[str] = None,
        limit: int = 1000,
    ) -> list[UsageRecord]:
        where = ["timestamp >= datetime('now', ?)"]
        params: list[Any] = [f"-{days} days"]
        if provider:
            where.append("provider = ?")
            params.append(provider)
        if model:
            where.append("model = ?")
            params.append(model)
        params.append(limit)
        sql = f"SELECT * FROM usage WHERE {' AND '.join(where)} ORDER BY timestamp DESC LIMIT ?"
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [self._row_to_record(r) for r in rows]

    def get_daily_stats(self, days: int = 30) -> list[dict]:
        sql = """
        SELECT
            date(timestamp) AS day,
            COUNT(*)        AS calls,
            SUM(input_tokens)  AS input_tokens,
            SUM(output_tokens) AS output_tokens,
            SUM(total_tokens)  AS total_tokens,
            SUM(cost_usd)      AS cost_usd,
            AVG(prompt_quality_score) AS avg_quality
        FROM usage
        WHERE timestamp >= datetime('now', ?)
        GROUP BY day
        ORDER BY day ASC
        """
        with self._connect() as conn:
            rows = conn.execute(sql, [f"-{days} days"]).fetchall()
        return [dict(r) for r in rows]

    def get_provider_stats(self, days: int = 30) -> list[dict]:
        sql = """
        SELECT
            provider,
            COUNT(*)        AS calls,
            SUM(total_tokens)  AS total_tokens,
            SUM(cost_usd)      AS cost_usd
        FROM usage
        WHERE timestamp >= datetime('now', ?)
        GROUP BY provider
        ORDER BY cost_usd DESC
        """
        with self._connect() as conn:
            rows = conn.execute(sql, [f"-{days} days"]).fetchall()
        return [dict(r) for r in rows]

    def get_model_stats(self, days: int = 30) -> list[dict]:
        sql = """
        SELECT
            provider, model,
            COUNT(*)        AS calls,
            SUM(total_tokens)  AS total_tokens,
            SUM(cost_usd)      AS cost_usd,
            AVG(prompt_quality_score) AS avg_quality
        FROM usage
        WHERE timestamp >= datetime('now', ?)
        GROUP BY provider, model
        ORDER BY cost_usd DESC
        """
        with self._connect() as conn:
            rows = conn.execute(sql, [f"-{days} days"]).fetchall()
        return [dict(r) for r in rows]

    def get_summary(self, days: int = 30) -> dict:
        sql = """
        SELECT
            COUNT(*)           AS total_calls,
            SUM(input_tokens)  AS total_input_tokens,
            SUM(output_tokens) AS total_output_tokens,
            SUM(total_tokens)  AS total_tokens,
            SUM(cost_usd)      AS total_cost_usd,
            AVG(cost_usd)      AS avg_cost_per_call,
            AVG(prompt_quality_score) AS avg_quality_score,
            MIN(timestamp)     AS first_call,
            MAX(timestamp)     AS last_call
        FROM usage
        WHERE timestamp >= datetime('now', ?)
        """
        sql_today = sql.replace("?", "'-1 days'")
        with self._connect() as conn:
            period = dict(conn.execute(sql, [f"-{days} days"]).fetchone())
            today = dict(conn.execute(sql_today).fetchone())
        return {"period_days": days, "period": period, "today": today}

    @staticmethod
    def _row_to_record(row: sqlite3.Row) -> UsageRecord:
        d = dict(row)
        return UsageRecord(**d)
