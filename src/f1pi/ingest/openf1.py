"""OpenF1 API fetcher (2023 onward) with local immutable raw JSON caching."""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from f1pi.config import DATA_DIR

OPENF1_BASE_URL = "https://api.openf1.org/v1"
RAW_OPENF1_DIR = DATA_DIR / "raw" / "openf1"
REQUEST_DELAY_SEC = 0.12


def _get_json_with_retry(
    client: httpx.Client, url: str, params: dict[str, Any] | None = None
) -> list[dict[str, Any]]:
    """Fetch JSON list from OpenF1 with backoff on 429/5xx."""
    backoff = 1.5
    for attempt in range(5):
        time.sleep(REQUEST_DELAY_SEC)
        resp = client.get(url, params=params, timeout=30.0)
        if resp.status_code == 200:
            data = resp.json()
            return data if isinstance(data, list) else []
        if resp.status_code in (429, 500, 502, 503, 504) and attempt < 4:
            retry_after = resp.headers.get("Retry-After")
            wait = float(retry_after) if retry_after and retry_after.isdigit() else backoff
            time.sleep(wait)
            backoff *= 2
            continue
        if resp.status_code == 404:
            return []
        resp.raise_for_status()
    raise RuntimeError(f"Failed to fetch {url} after retries")


def _save_raw(path: Path, payload: Any, compact: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if compact:
        path.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    else:
        path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def fetch_openf1_season_sessions(
    year: int,
    raw_root: Path = RAW_OPENF1_DIR,
    force: bool = False,
) -> list[dict[str, Any]]:
    """Fetch and cache the list of Race sessions for a given year (2023+)."""
    if year < 2023:
        return []
    year_dir = raw_root / str(year)
    sessions_path = year_dir / "sessions.json"
    if not force and sessions_path.exists():
        return json.loads(sessions_path.read_text(encoding="utf-8"))["sessions"]

    fetched_at = datetime.now(timezone.utc).isoformat()
    with httpx.Client(headers={"User-Agent": "f1pi/0.1.0"}) as client:
        sessions = _get_json_with_retry(
            client,
            f"{OPENF1_BASE_URL}/sessions",
            params={"year": year, "session_name": "Race"},
        )
    _save_raw(
        sessions_path,
        {
            "source": "openf1",
            "year": year,
            "fetched_at": fetched_at,
            "sessions": sessions,
        },
    )
    return sessions


def fetch_openf1_session_bundle(
    year: int,
    session_key: int,
    raw_root: Path = RAW_OPENF1_DIR,
    include_intervals: bool = False,
    force: bool = False,
) -> Path:
    """Fetch and cache OpenF1 endpoints for one Race session_key."""
    sess_dir = raw_root / str(year) / str(session_key)
    sess_dir.mkdir(parents=True, exist_ok=True)
    fetched_at = datetime.now(timezone.utc).isoformat()

    endpoints = ["drivers", "overtakes", "stints", "pit", "weather", "race_control", "laps"]
    if include_intervals:
        endpoints.append("intervals")

    with httpx.Client(headers={"User-Agent": "f1pi/0.1.0"}) as client:
        for ep in endpoints:
            out_path = sess_dir / f"{ep}.json"
            if not force and out_path.exists():
                continue
            rows = _get_json_with_retry(
                client,
                f"{OPENF1_BASE_URL}/{ep}",
                params={"session_key": session_key},
            )
            _save_raw(
                out_path,
                {
                    "source": "openf1",
                    "year": year,
                    "session_key": session_key,
                    "endpoint": ep,
                    "fetched_at": fetched_at,
                    "data": rows,
                },
                compact=(ep in ("laps", "intervals")),
            )
    return sess_dir
