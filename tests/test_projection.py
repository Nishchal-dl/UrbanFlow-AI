import logging
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from app.backend import model as m
from app.backend import projection as pj

SEED = Path(__file__).resolve().parents[1] / "data" / "seed" / "seed.npz"


@pytest.fixture(scope="module")
def seed():
    return pj.load_seed(SEED)


@pytest.fixture(scope="module")
def net():
    return m.load_model()


def truncated(seed, cutoff):
    """The committed seed as if its cutoff were the hour before `cutoff`."""
    n = seed.hours.get_loc(pd.Timestamp(cutoff))
    return pj.Seed(seed.hours[:n], seed.actual[:n], seed.forecast[:n], seed.baseline,
                   seed.zone_ids, seed.meta)


def test_missing_seed_refuses_with_clear_message(tmp_path):
    with pytest.raises(SystemExit, match="seed.npz.*build_seed"):
        pj.load_seed(tmp_path / "seed.npz")


def test_first_projection_step_equals_seed_one_step_forecast(seed, net):
    s = truncated(seed, "2026-08-01 00:00")
    p = pj.Projector(s, net)
    p.extend_to(pd.Timestamp("2026-08-01 00:00"))
    assert list(p.hours) == [pd.Timestamp("2026-08-01 00:00")]
    i = seed.hours.get_loc(pd.Timestamp("2026-08-01 00:00"))
    np.testing.assert_allclose(p.values[0], seed.forecast[i], rtol=1e-4, atol=1e-3)


def test_projects_cutoff_to_now_plus_one_and_appends_hourly(seed, net, caplog):
    p = pj.Projector(seed, net)
    with caplog.at_level(logging.INFO):
        p.extend_to(pj.target_hour(pd.Timestamp("2026-10-01 02:40")))
    assert p.end == pd.Timestamp("2026-10-01 03:00")
    assert p.values.shape == (4, 50) and (p.values >= 0).all()
    assert "projection" in caplog.text
    before = p.values.copy()
    p.extend_to(pj.target_hour(pd.Timestamp("2026-10-01 03:05")))
    assert p.end == pd.Timestamp("2026-10-01 04:00")
    np.testing.assert_array_equal(p.values[:4], before)  # appending never rewrites history


def test_startup_serves_only_after_projection(monkeypatch):
    from fastapi.testclient import TestClient
    from app.backend import main
    monkeypatch.setattr(main, "now", lambda: pd.Timestamp("2026-10-01 01:10"))
    with TestClient(main.app):
        assert main.app.state.projector.end == pd.Timestamp("2026-10-01 02:00")


@pytest.mark.slow
def test_backtest_from_aug_1_matches_ticket_03(seed, net):
    s = truncated(seed, "2026-08-01 00:00")
    p = pj.Projector(s, net)
    p.extend_to(pd.Timestamp("2026-09-30 23:00"))
    cut = seed.hours.get_loc(pd.Timestamp("2026-08-01 00:00"))
    y = seed.actual[cut:]
    rec = p.values
    assert rec.shape == y.shape
    h = np.arange(1, len(y) + 1)
    for lo, hi, mae in [(1, 1, 13.87), (7, 24, 13.65), (73, 168, 17.17), (721, 1464, 19.76)]:
        sl = (h >= lo) & (h <= hi)
        assert abs(np.abs(rec[sl] - y[sl]).mean() - mae) < 0.05, (lo, hi)
    tr = pd.DataFrame(seed.actual[:cut], index=seed.hours[:cut])
    tab = tr.groupby([tr.index.day_of_week, tr.index.hour]).mean()
    fut = seed.hours[cut:]
    base = tab.loc[list(zip(fut.day_of_week, fut.hour))].to_numpy()
    pm = pd.Series(np.abs(rec - y).mean(1)).rolling(24, min_periods=1).mean()
    bm = pd.Series(np.abs(base - y).mean(1)).rolling(24, min_periods=1).mean()
    assert np.where(pm.values > bm.values)[0][0] + 1 == 58
