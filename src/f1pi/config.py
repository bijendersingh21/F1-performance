"""Configuration, eras, and analytical constants for F1 Performance Intelligence."""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
RAW_JOLPICA_DIR = DATA_DIR / "raw" / "jolpica"
DEFAULT_DB_PATH = DATA_DIR / "f1pi.sqlite"

JOLPICA_BASE_URL = "https://api.jolpi.ca/ergast/f1"

# Scope and rule constants (locked per user decision)
START_YEAR = 2022
END_YEAR = 2026
MIN_SHARED_STARTS = 15  # >= 15 shared Grand Prix starts required for detailed comparison

ERAS: dict[str, tuple[int, int]] = {
    "ground_effect_2022_2025": (2022, 2025),
    "regs_2026": (2026, 2026),
}

# Seasons marked in-progress
IN_PROGRESS_SEASONS: set[int] = {2026}

# Standard Grand Prix win points per season (used for normalised points s_i = p_i / p_max)
WIN_POINTS_BY_SEASON: dict[int, float] = {
    2022: 25.0,
    2023: 25.0,
    2024: 25.0,
    2025: 25.0,
    2026: 25.0,
}


class EraMismatchError(ValueError):
    """Raised when an analysis attempts to compare metrics across regulation eras."""


def get_era_for_season(season: int) -> str:
    """Return the regulation era identifier for a supported season (2022-2026)."""
    if season < START_YEAR or season > END_YEAR:
        raise ValueError(
            f"Season {season} is outside supported range ({START_YEAR}-{END_YEAR})."
        )
    for era_name, (start, end) in ERAS.items():
        if start <= season <= end:
            return era_name
    raise ValueError(f"No era configured for season {season}.")


def assert_single_era(seasons: list[int] | set[int]) -> str:
    """Ensure all seasons belong to the same regulation era; raise EraMismatchError otherwise."""
    eras = {get_era_for_season(s) for s in seasons}
    if not eras:
        raise ValueError("At least one season must be provided.")
    if len(eras) > 1:
        raise EraMismatchError(
            f"Cross-era comparison is forbidden by plan rules. Eras found: {sorted(eras)}"
        )
    return next(iter(eras))
