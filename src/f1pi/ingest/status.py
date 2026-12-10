"""Status, DNF classification, and time-parsing utilities."""

from dataclasses import dataclass

MECHANICAL_KEYWORDS = (
    "engine",
    "power unit",
    "gearbox",
    "transmission",
    "hydraulics",
    "hydraulic",
    "brake",
    "electrical",
    "electronics",
    "suspension",
    "overheating",
    "cooling",
    "water leak",
    "water pressure",
    "oil leak",
    "oil pressure",
    "fuel",
    "exhaust",
    "turbo",
    "battery",
    "ers",
    "mgu",
    "clutch",
    "steering",
    "driveshaft",
    "throttle",
    "mechanical",
    "differential",
    "radiator",
    "axle",
    "vibrations",
    "undertray",
)

INCIDENT_KEYWORDS = (
    "accident",
    "collision",
    "spun off",
    "damage",
    "debris",
    "puncture",
    "tyre",
    "wheel",
    "crash",
)


@dataclass(frozen=True)
class StatusClassification:
    """Normalized classification of a race finish/retirement status."""

    dnf_category: str  # finished | mechanical | incident | dsq | dns | other
    cause_uncertain: bool
    missing_reason: str | None


def classify_status(status: str, position_text: str) -> StatusClassification:
    """Classify a Jolpica race status string into a canonical DNF category."""
    norm = (status or "").strip()
    lower = norm.lower()
    pos_txt = (position_text or "").strip().upper()

    if lower == "finished" or lower.startswith("+") or "lap" in lower:
        return StatusClassification("finished", False, None)

    if pos_txt in {"W", "DNQ", "DNP", "EX"} or any(
        k in lower for k in ("did not start", "withdrew", "did not qualify", "not classified")
    ):
        if "did not start" in lower or pos_txt == "W" or "withdrew" in lower:
            return StatusClassification("dns", False, norm or "DNS/Withdrew")
        if "did not qualify" in lower or pos_txt == "DNQ":
            return StatusClassification("dns", False, norm or "DNQ")

    if "disqualified" in lower or pos_txt == "D":
        return StatusClassification("dsq", False, norm or "Disqualified")

    if any(k in lower for k in INCIDENT_KEYWORDS):
        return StatusClassification("incident", True, norm)

    if any(k in lower for k in MECHANICAL_KEYWORDS):
        return StatusClassification("mechanical", False, norm)

    # Generic statuses like "Retired" or "Technical" cannot be attributed cleanly
    return StatusClassification("other", True, norm or "Unknown")


def parse_time_ms(value: str | None) -> int | None:
    """Parse an F1 lap/qualifying time string like '1:29.179' or '24.899' into milliseconds."""
    if value is None:
        return None
    text = value.strip()
    if not text:
        return None

    parts = text.split(":")
    try:
        if len(parts) == 1:
            seconds = float(parts[0])
            return int(round(seconds * 1000))
        if len(parts) == 2:
            minutes = int(parts[0])
            seconds = float(parts[1])
            return int(round((minutes * 60 + seconds) * 1000))
        if len(parts) == 3:
            hours = int(parts[0])
            minutes = int(parts[1])
            seconds = float(parts[2])
            return int(round((hours * 3600 + minutes * 60 + seconds) * 1000))
    except ValueError:
        return None
    return None
