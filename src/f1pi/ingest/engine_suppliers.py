"""Power unit supplier mapping per constructor and season (2022-2026)."""

# Exact constructor_ids as returned by Jolpica/Ergast (no merging across rebrands).
# Note: 2026 entries can be updated/verified directly against ingested 2026 constructor IDs.
ENGINE_SUPPLIER_MAP: dict[int, dict[str, str]] = {
    2022: {
        "red_bull": "Red Bull Powertrains",
        "ferrari": "Ferrari",
        "mercedes": "Mercedes",
        "mclaren": "Mercedes",
        "alpine": "Renault",
        "alfa": "Ferrari",
        "aston_martin": "Mercedes",
        "haas": "Ferrari",
        "alphatauri": "Red Bull Powertrains",
        "williams": "Mercedes",
    },
    2023: {
        "red_bull": "Honda RBPT",
        "mercedes": "Mercedes",
        "ferrari": "Ferrari",
        "mclaren": "Mercedes",
        "aston_martin": "Mercedes",
        "alpine": "Renault",
        "williams": "Mercedes",
        "alphatauri": "Honda RBPT",
        "alfa": "Ferrari",
        "haas": "Ferrari",
    },
    2024: {
        "red_bull": "Honda RBPT",
        "ferrari": "Ferrari",
        "mclaren": "Mercedes",
        "mercedes": "Mercedes",
        "aston_martin": "Mercedes",
        "rb": "Honda RBPT",
        "haas": "Ferrari",
        "williams": "Mercedes",
        "alpine": "Renault",
        "sauber": "Ferrari",
    },
    2025: {
        "mclaren": "Mercedes",
        "ferrari": "Ferrari",
        "red_bull": "Honda RBPT",
        "mercedes": "Mercedes",
        "aston_martin": "Mercedes",
        "alpine": "Renault",
        "haas": "Ferrari",
        "rb": "Honda RBPT",
        "williams": "Mercedes",
        "sauber": "Ferrari",
    },
    2026: {
        "mclaren": "Mercedes",
        "mercedes": "Mercedes",
        "ferrari": "Ferrari",
        "red_bull": "Red Bull Ford",
        "rb": "Red Bull Ford",
        "aston_martin": "Honda",
        "alpine": "Mercedes",
        "williams": "Mercedes",
        "haas": "Ferrari",
        "audi": "Audi",
        "sauber": "Audi",
        "cadillac": "Ferrari",
    },
}


def get_engine_supplier(season: int, constructor_id: str) -> str:
    """Return engine supplier for (season, constructor_id), or 'Unknown' if unmapped."""
    return ENGINE_SUPPLIER_MAP.get(season, {}).get(constructor_id, "Unknown")
