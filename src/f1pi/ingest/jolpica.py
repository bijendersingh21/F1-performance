"""Jolpica F1 API fetcher with local immutable raw-response caching."""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from f1pi.config import JOLPICA_BASE_URL, RAW_JOLPICA_DIR

REQUEST_DELAY_SEC = 0.35
PAGE_LIMIT = 100


def _get_json_with_retry(
    client: httpx.Client, url: str, params: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Fetch JSON with polite backoff on rate limits (429) or transient 5xx errors."""
    backoff = 1.5
    for attempt in range(5):
        time.sleep(REQUEST_DELAY_SEC)
        resp = client.get(url, params=params, timeout=30.0)
        if resp.status_code == 200:
            return resp.json()
        if resp.status_code in (429, 500, 502, 503, 504) and attempt < 4:
            retry_after = resp.headers.get("Retry-After")
            wait = float(retry_after) if retry_after and retry_after.isdigit() else backoff
            time.sleep(wait)
            backoff *= 2
            continue
        resp.raise_for_status()
    raise RuntimeError(f"Failed to fetch {url} after retries")


def _fetch_paginated_races(
    client: httpx.Client, endpoint: str, list_key: str
) -> list[dict[str, Any]]:
    """Fetch all pages of a RaceTable endpoint and merge rows by (season, round)."""
    offset = 0
    total = None
    races_by_round: dict[str, dict[str, Any]] = {}

    while total is None or offset < total:
        payload = _get_json_with_retry(
            client,
            f"{JOLPICA_BASE_URL}/{endpoint}",
            params={"limit": PAGE_LIMIT, "offset": offset},
        )
        mrdata = payload["MRData"]
        total = int(mrdata["total"])
        races = mrdata["RaceTable"].get("Races", [])
        if not races:
            break

        for race in races:
            r_key = f"{race['season']}_{int(race['round']):02d}"
            if r_key not in races_by_round:
                races_by_round[r_key] = dict(race)
                races_by_round[r_key][list_key] = list(race.get(list_key, []))
            else:
                races_by_round[r_key][list_key].extend(race.get(list_key, []))

        offset += int(mrdata["limit"])

    return sorted(races_by_round.values(), key=lambda r: int(r["round"]))


def _save_raw(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def fetch_season(
    season: int,
    raw_root: Path = RAW_JOLPICA_DIR,
    force: bool = False,
    include_pitstops: bool = True,
) -> Path:
    """Download and cache one season's Jolpica responses locally."""
    season_dir = raw_root / str(season)
    season_dir.mkdir(parents=True, exist_ok=True)
    fetched_at = datetime.now(timezone.utc).isoformat()

    with httpx.Client(headers={"User-Agent": "f1pi/0.1.0"}) as client:
        # 1. Schedule
        sched_path = season_dir / "schedule.json"
        if force or not sched_path.exists():
            sched_payload = _get_json_with_retry(
                client, f"{JOLPICA_BASE_URL}/{season}.json", params={"limit": PAGE_LIMIT}
            )
            races = sched_payload["MRData"]["RaceTable"].get("Races", [])
            _save_raw(
                sched_path,
                {
                    "source": "jolpica",
                    "season": season,
                    "fetched_at": fetched_at,
                    "races": races,
                },
            )
        else:
            races = json.loads(sched_path.read_text(encoding="utf-8"))["races"]

        # 2. Results, Qualifying, Sprint
        endpoints = [
            ("results.json", f"{season}/results.json", "Results"),
            ("qualifying.json", f"{season}/qualifying.json", "QualifyingResults"),
            ("sprint.json", f"{season}/sprint.json", "SprintResults"),
        ]
        for filename, endpoint, list_key in endpoints:
            out_path = season_dir / filename
            if force or not out_path.exists():
                merged = _fetch_paginated_races(client, endpoint, list_key)
                _save_raw(
                    out_path,
                    {
                        "source": "jolpica",
                        "season": season,
                        "fetched_at": fetched_at,
                        "races": merged,
                    },
                )

        # 3. Official driver standings (used for automated verification checks)
        stand_path = season_dir / "driver_standings.json"
        if force or not stand_path.exists():
            stand_payload = _get_json_with_retry(
                client,
                f"{JOLPICA_BASE_URL}/{season}/driverStandings.json",
                params={"limit": PAGE_LIMIT},
            )
            standings_lists = stand_payload["MRData"]["StandingsTable"].get("StandingsLists", [])
            standings = standings_lists[0].get("DriverStandings", []) if standings_lists else []
            _save_raw(
                stand_path,
                {
                    "source": "jolpica",
                    "season": season,
                    "fetched_at": fetched_at,
                    "standings": standings,
                },
            )

        # 4. Pit stops per round (optional, cached per round)
        if include_pitstops:
            pit_dir = season_dir / "pitstops"
            pit_dir.mkdir(parents=True, exist_ok=True)
            for race in races:
                rnd = int(race["round"])
                pit_path = pit_dir / f"round_{rnd:02d}.json"
                if force or not pit_path.exists():
                    merged_pits = _fetch_paginated_races(
                        client, f"{season}/{rnd}/pitstops.json", "PitStops"
                    )
                    stops = merged_pits[0].get("PitStops", []) if merged_pits else []
                    _save_raw(
                        pit_path,
                        {
                            "source": "jolpica",
                            "season": season,
                            "round": rnd,
                            "fetched_at": fetched_at,
                            "pitstops": stops,
                        },
                    )

    return season_dir
