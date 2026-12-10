"""Database and cached data dependencies for the FastAPI backend."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Generator
from functools import lru_cache
from pathlib import Path
from typing import Any

from f1pi.config import DEFAULT_DB_PATH
from f1pi.ingest.openf1 import RAW_OPENF1_DIR
from f1pi.ingest.openf1_sync import _match_race_id


def get_db() -> Generator[sqlite3.Connection, None, None]:
    """Yield a read-only SQLite connection per request."""
    conn = sqlite3.connect(f"file:{DEFAULT_DB_PATH}?mode=ro", uri=True, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


@lru_cache(maxsize=8)
def load_openf1_sessions_index(year: int) -> dict[str, dict[str, Any]]:
    """Map race_id -> OpenF1 session directory & metadata (cached in memory)."""
    year_dir = RAW_OPENF1_DIR / str(year)
    sessions_file = year_dir / "sessions.json"
    if not sessions_file.exists():
        return {}
    sessions = json.loads(sessions_file.read_text(encoding="utf-8")).get("sessions", [])
    out: dict[str, dict[str, Any]] = {}
    with sqlite3.connect(f"file:{DEFAULT_DB_PATH}?mode=ro", uri=True) as conn:
        for s in sessions:
            sk = s.get("session_key")
            if not sk:
                continue
            sdir = year_dir / str(sk)
            if not sdir.is_dir():
                continue
            rid = _match_race_id(conn, year, s)
            if rid:
                out[rid] = {"session_key": int(sk), "dir": sdir, "meta": s}
    return out


def load_openf1_endpoint(session_dir: Path, endpoint: str) -> list[dict[str, Any]]:
    """Read one cached OpenF1 endpoint JSON file."""
    path = session_dir / f"{endpoint}.json"
    if not path.exists():
        return []
    payload = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(payload, dict):
        return payload.get("data") or []
    return []
