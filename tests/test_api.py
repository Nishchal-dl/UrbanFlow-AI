from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.backend import main
from app.backend import model as m
from app.backend import projection as pj

SEED = pj.load_seed(Path(__file__).resolve().parents[1] / "data" / "seed" / "seed.npz")
NOW = pd.Timestamp("2026-10-01 01:10")


@pytest.fixture(scope="module")
def client():
    mp = pytest.MonkeyPatch()
    mp.setattr(main, "now", lambda: NOW)
    with TestClient(main.app) as c:
        yield c
    mp.undo()


def test_meta(client):
    r = client.get("/api/meta").json()
    assert r["seed_cutoff"] == "2026-09-30T23:00:00"
    assert r["projection_end"] == "2026-10-01T02:00:00"
    assert r["trust_horizon_hours"] == 48
    assert r["timezone"] == "America/New_York"
    assert r["model_sha256"] == SEED.meta["model_sha256"]
    assert r["seed_file"]["name"] == "seed.npz" and len(r["seed_file"]["sha256"]) == 64
    assert r["zones"][0] == {"id": 132, "name": "JFK Airport", "borough": "Queens"}
    assert len(r["zones"]) == 50 and r["server_time"].startswith("2026-10-01T01:10")


def test_series_zone_aligned_with_nulls(client):
    r = client.get("/api/series", params={"zone": 132}).json()
    n = len(SEED.hours)
    assert len(r["hours"]) == n + 3 and r["hours"][0] == "2026-04-01T00:00:00"
    assert r["hours"][-1] == "2026-10-01T02:00:00"
    assert r["actual"][n - 1] == pytest.approx(float(SEED.actual[-1, 0]))
    assert r["actual"][n] is None and r["forecast"][0] is None
    assert r["projection"][n - 1] is None and r["projection"][n] is not None
    assert len(r["actual"]) == len(r["forecast"]) == len(r["projection"]) == n + 3


def test_series_all_is_sum_of_zones(client):
    r = client.get("/api/series", params={"zone": "all"}).json()
    assert r["actual"][100] == pytest.approx(float(SEED.actual[100].sum()), rel=1e-5)


def test_baseline_aligned(client):
    hours = client.get("/api/series?zone=all").json()["hours"]
    b = client.get("/api/baseline", params={"zone": 132}).json()["baseline"]
    assert len(b) == len(hours)
    t = pd.Timestamp(hours[5])  # 2026-04-01 05:00, a Wednesday
    assert b[5] == pytest.approx(float(SEED.baseline[0, t.day_of_week, t.hour]), rel=1e-5)


@pytest.mark.parametrize("q", ["/api/series?zone=1", "/api/series?zone=abc", "/api/baseline?zone=264",
                               "/api/hotspots?hour=2026-03-01T00:00", "/api/hotspots?hour=2026-10-01T02:00"])
def test_bad_zone_or_hour_errors(client, q):
    r = client.get(q)
    assert r.status_code in (404, 422) and "detail" in r.json()


def test_hotspots_forecast_before_cutoff(client):
    rows = client.get("/api/hotspots", params={"hour": "2026-09-30T21:00", "n": 5}).json()
    assert len(rows) == 5 and all(x["kind"] == "forecast" for x in rows)
    i = SEED.hours.get_loc(pd.Timestamp("2026-09-30 22:00"))
    top = int(np.argmax(SEED.forecast[i]))
    assert rows[0]["zone_id"] == m.ZONES[top]
    assert rows[0]["value"] == pytest.approx(float(SEED.forecast[i, top]), rel=1e-5)
    assert rows[0]["actual"] == pytest.approx(float(SEED.actual[i, top]))
    assert [x["value"] for x in rows] == sorted((x["value"] for x in rows), reverse=True)


def test_hotspots_projection_after_cutoff(client):
    rows = client.get("/api/hotspots", params={"hour": "2026-09-30T23:00"}).json()
    assert len(rows) == 10 and all(x["kind"] == "projection" and "actual" not in x for x in rows)
    assert rows[0]["borough"] and rows[0]["zone_name"]


def test_static_root_served(client):
    assert client.get("/").status_code == 200


def test_hotspots_first_week_is_empty_list(client):
    r = client.get("/api/hotspots", params={"hour": "2026-04-02T10:00"})
    assert r.status_code == 200 and r.json() == []


def test_zone_lookup_covers_model_zones_with_borough():
    from app.backend import zones as zn
    assert set(zn.ZONES) == set(m.ZONES)
    assert zn.info(132)["borough"] == "Queens" and zn.info(161)["borough"] == "Manhattan"
    with pytest.raises(KeyError):
        zn.info(9999)


def test_seed_zone_mismatch_fails_loudly(tmp_path):
    z = dict(np.load(pj.SEED_PATH))
    z["zone_ids"] = z["zone_ids"][::-1]
    p = tmp_path / "bad.npz"
    np.savez(p, **z)
    with pytest.raises(SystemExit, match="zone"):
        pj.load_seed(p)
