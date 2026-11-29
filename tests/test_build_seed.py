import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

from app.backend import model as m

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
if not RAW.exists():
    RAW = Path(r"E:\Github\capstone project\data\raw")
MONTHS = [f"2026-0{i}" for i in range(4, 10)]
H = (30 + 31 + 30 + 31 + 31 + 30) * 24  # Apr 1 00:00 .. Sep 30 23:00


@pytest.fixture(scope="module")
def seed(tmp_path_factory):
    if not all((RAW / f"yellow_tripdata_{x}.parquet").exists() for x in MONTHS):
        pytest.skip("data/raw/ absent")
    from app.prep import build_seed
    out = tmp_path_factory.mktemp("seed") / "seed.npz"
    build_seed.build(RAW, out)
    return dict(np.load(out, allow_pickle=False))


def test_shapes_and_hours(seed):
    assert seed["hours"].shape == (H,)
    assert seed["hours"][0] == "2026-04-01T00:00" and seed["hours"][-1] == "2026-09-30T23:00"
    assert seed["actual"].shape == seed["forecast"].shape == (H, 50)
    assert seed["baseline"].shape == (50, 7, 24)
    assert list(seed["zone_ids"]) == m.ZONES


def test_forecast_nan_only_for_first_week(seed):
    f = seed["forecast"]
    assert np.isnan(f[:168]).all() and not np.isnan(f[168:]).any()
    assert abs(np.abs(f[168:] - seed["actual"][168:]).mean() - 11.78) <= 0.02


def test_baseline_is_zone_dow_hour_mean(seed):
    # 2026-04-01 is a Wednesday (dow 2); hour 8 for zone index 0
    a = seed["actual"][:, 0]
    idx = [i for i in range(H) if ((i // 24) + 2) % 7 == 2 and i % 24 == 8]
    assert seed["baseline"][0, 2, 8] == pytest.approx(a[idx].mean(), rel=1e-5)


def test_meta(seed):
    meta = json.loads(str(seed["meta"]))
    assert meta["seed_cutoff"] == "2026-09-30T23:00"
    assert [s["name"] for s in meta["source_files"]] == [f"yellow_tripdata_{x}.parquet" for x in MONTHS]
    sha = hashlib.sha256((m.RESULTS / "lstm_best.pt").read_bytes()).hexdigest()
    assert meta["model_sha256"] == sha and meta["generated_at"]


def test_committed_seed_exists():
    p = ROOT / "data" / "seed" / "seed.npz"
    assert p.exists() and json.loads(str(np.load(p)["meta"]))["seed_cutoff"] == "2026-09-30T23:00"
