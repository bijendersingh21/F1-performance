"""Integration tests for the FastAPI production backend."""

from __future__ import annotations

from fastapi.testclient import TestClient

from f1pi.api.app import app

client = TestClient(app)


def test_api_health_and_seasons() -> None:
    r = client.get("/api/health")
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "ok"
    assert data["seasons"] == [2022, 2023, 2024, 2025, 2026]

    s = client.get("/api/seasons")
    assert s.status_code == 200
    assert len(s.json()["seasons"]) == 5


def test_api_home_standings_and_teammates() -> None:
    home = client.get("/api/home?season=2024")
    assert home.status_code == 200
    assert home.json()["era"] == "ground_effect_2022_2025"
    assert len(home.json()["top_drivers"]) == 5
    assert len(home.json()["quali_grid_race"]) >= 18

    st = client.get("/api/standings?season=2024")
    assert st.status_code == 200
    st_json = st.json()
    assert len(st_json["drivers"]) >= 20
    assert len(st_json["constructors"]) == 10
    assert len(st_json["reliability"]["rows"]) >= 20

    tm = client.get("/api/teammates?season=2024")
    assert tm.status_code == 200
    pairs = tm.json()["pairs"]
    assert any(p["detailed_available"] for p in pairs)
    assert any(not p["detailed_available"] and p["status_message"] == "Not enough data to compare" for p in pairs)


def test_api_race_detail_openf1_and_era_guard() -> None:
    race = client.get("/api/races/2024_01")
    assert race.status_code == 200
    rj = race.json()
    assert rj["race"]["weather_condition"] in ("dry", "wet", "mixed")
    assert rj["tyres"] is not None
    assert rj["pit_strategy"] is not None
    assert rj["overtakes"] is not None
    assert len(rj["sector_traps"]) >= 18

    tel = client.get("/api/races/2024_01/telemetry?drivers=max_verstappen,leclerc")
    assert tel.status_code == 200
    tj = tel.json()
    assert tj["available"] is True
    assert len(tj["traces"]) == 2
    assert len(tj["traces"][0]["samples"]) > 100
    assert len(tj["track_map"]) > 100

    # Cross-era comparison must return HTTP 400
    bad = client.get("/api/season-comparison?seasons=2024,2026")
    assert bad.status_code == 400
    assert bad.json()["error"] == "era_mismatch"

    # Same-era comparison succeeds
    good = client.get("/api/season-comparison?seasons=2022,2023,2024,2025")
    assert good.status_code == 200
    assert good.json()["era"] == "ground_effect_2022_2025"


def test_api_constructors_drivers_h2h_and_pit_tyres() -> None:
    con = client.get("/api/constructors?season=2024")
    assert con.status_code == 200
    assert len(con.json()["car_pace"]) == 10
    assert len(con.json()["power_units"]) == 4

    drv = client.get("/api/drivers/2024/max_verstappen")
    assert drv.status_code == 200
    assert drv.json()["profile"]["qualifying"]["status"] == "OK"

    h2h = client.get("/api/h2h?season=2024")
    assert h2h.status_code == 200
    assert h2h.json()["available"] is True
    assert len(h2h.json()["shared_circuit_results"]) >= 20

    pt = client.get("/api/pit-tyres?season=2024")
    assert pt.status_code == 200
    assert pt.json()["overtake_calibration"]["calibrated_tau_sec"] == 1.404


def test_spa_static_serving() -> None:
    root = client.get("/")
    assert root.status_code == 200
    assert "F1 Performance Intelligence" in root.text

    spa_route = client.get("/teammates")
    assert spa_route.status_code == 200
    assert "F1 Performance Intelligence" in spa_route.text


def test_telemetry_tmp_fallback(tmp_path, monkeypatch) -> None:
    import json
    from pathlib import Path
    from f1pi.ingest import openf1_telemetry

    fake_tmp = tmp_path / "tmp_dir"
    fake_tmp.mkdir()
    monkeypatch.setattr(openf1_telemetry.tempfile, "gettempdir", lambda: str(fake_tmp))

    # Point primary session_dir to a path whose write fails with OSError
    unwritable = tmp_path / "locked_session"
    orig_write = Path.write_text

    def guarded_write(self: Path, data: str, encoding: str = "utf-8") -> int:
        if "locked_session" in str(self):
            raise PermissionError("Read-only container filesystem")
        return orig_write(self, data, encoding=encoding)

    monkeypatch.setattr(Path, "write_text", guarded_write)
    monkeypatch.setattr(
        openf1_telemetry,
        "_fetch_openf1_literal",
        lambda ep, q: [{"date": "2024-03-02T15:18:15", "speed": 250}] if ep == "car_data" else [],
    )

    out = openf1_telemetry.get_or_fetch_lap_telemetry(
        unwritable,
        9472,
        1,
        {"lap_number": 99, "date_start": "2024-03-02T15:18:15+00:00", "lap_duration": 95.0},
    )
    assert out["lap_number"] == 99
    assert (fake_tmp / "f1pi_telemetry" / "9472" / "drv_1_lap_99.json").exists()
    cached = json.loads((fake_tmp / "f1pi_telemetry" / "9472" / "drv_1_lap_99.json").read_text())
    assert cached["car_data"][0]["speed"] == 250
