"""轻量 SQLite 持久化。

用于保存当前工作流、生成内容和活动实际数据。敏感 API Key 不写入数据库。
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path

from .config import DB_PATH


def _connect() -> sqlite3.Connection:
    Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _connect() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS app_state (
                state_key TEXT PRIMARY KEY,
                state_json TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS generated_content (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_name TEXT NOT NULL,
                segment TEXT NOT NULL,
                content_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS workflow_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event TEXT NOT NULL,
                detail TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )


def save_state(key: str, payload: dict) -> None:
    serialized = json.dumps(payload, ensure_ascii=False, default=str)
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO app_state(state_key, state_json, updated_at) VALUES(?,?,?)
            ON CONFLICT(state_key) DO UPDATE SET
              state_json=excluded.state_json, updated_at=excluded.updated_at
            """,
            (key, serialized, datetime.now().isoformat(timespec="seconds")),
        )


def load_state(key: str) -> dict | None:
    with _connect() as conn:
        row = conn.execute("SELECT state_json FROM app_state WHERE state_key=?", (key,)).fetchone()
    if not row:
        return None
    try:
        return json.loads(row["state_json"])
    except json.JSONDecodeError:
        return None


def save_content(product_name: str, segment: str, content: dict) -> None:
    with _connect() as conn:
        conn.execute(
            "INSERT INTO generated_content(product_name, segment, content_json, created_at) VALUES(?,?,?,?)",
            (
                product_name,
                segment,
                json.dumps(content, ensure_ascii=False, default=str),
                datetime.now().isoformat(timespec="seconds"),
            ),
        )


def log_event(event: str, detail: dict | str) -> None:
    if isinstance(detail, dict):
        detail = json.dumps(detail, ensure_ascii=False, default=str)
    with _connect() as conn:
        conn.execute(
            "INSERT INTO workflow_log(event, detail, created_at) VALUES(?,?,?)",
            (event, str(detail), datetime.now().isoformat(timespec="seconds")),
        )


def state_exists() -> bool:
    with _connect() as conn:
        row = conn.execute("SELECT 1 FROM app_state LIMIT 1").fetchone()
    return bool(row)