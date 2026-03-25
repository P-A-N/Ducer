"""Step cache — SQLite-backed cache for write_step parameters."""

from __future__ import annotations

import hashlib
import json
import logging
import sqlite3
from pathlib import Path

log = logging.getLogger(__name__)

_DB_DIR = Path.home() / ".ducer"
_DB_PATH = _DB_DIR / "step_cache.db"


def _get_conn() -> sqlite3.Connection:
    _DB_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(_DB_PATH))
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS step_cache (
            spec_path   TEXT NOT NULL,
            spec_hash   TEXT NOT NULL,
            step_id     INTEGER NOT NULL,
            params_json TEXT NOT NULL,
            PRIMARY KEY (spec_path, spec_hash, step_id)
        )
        """
    )
    conn.commit()
    return conn


def spec_hash(spec_path: str) -> str:
    """Compute SHA256 hash of a spec file's contents."""
    content = Path(spec_path).resolve().read_bytes()
    return hashlib.sha256(content).hexdigest()


def save_step(
    spec_path: str,
    file_hash: str,
    step_id: int,
    params: dict,
) -> None:
    """Save write_step parameters to the cache."""
    conn = _get_conn()
    try:
        conn.execute(
            """
            INSERT OR REPLACE INTO step_cache
                (spec_path, spec_hash, step_id, params_json)
            VALUES (?, ?, ?, ?)
            """,
            (spec_path, file_hash, step_id, json.dumps(params, ensure_ascii=False)),
        )
        conn.commit()
        log.info("Cache saved: spec=%s step=%d", spec_path, step_id)
    finally:
        conn.close()


def load_step(
    spec_path: str,
    file_hash: str,
    step_id: int,
) -> dict | None:
    """Load cached write_step parameters. Returns None on miss."""
    conn = _get_conn()
    try:
        row = conn.execute(
            """
            SELECT params_json FROM step_cache
            WHERE spec_path = ? AND spec_hash = ? AND step_id = ?
            """,
            (spec_path, file_hash, step_id),
        ).fetchone()
        if row is None:
            log.debug("Cache miss: spec=%s step=%d", spec_path, step_id)
            return None
        log.info("Cache hit: spec=%s step=%d", spec_path, step_id)
        return json.loads(row[0])
    finally:
        conn.close()


def clear(spec_path: str | None = None) -> int:
    """Clear cache entries. Returns number of deleted rows.

    Parameters
    ----------
    spec_path : str, optional
        If given, only clear entries for this spec file.
        If None, clear all entries.
    """
    conn = _get_conn()
    try:
        if spec_path:
            cursor = conn.execute(
                "DELETE FROM step_cache WHERE spec_path = ?",
                (spec_path,),
            )
        else:
            cursor = conn.execute("DELETE FROM step_cache")
        conn.commit()
        count = cursor.rowcount
        log.info("Cache cleared: %d entries deleted", count)
        return count
    finally:
        conn.close()
