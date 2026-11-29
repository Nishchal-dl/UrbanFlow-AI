from pathlib import Path

import numpy as np
import pytest

from app.backend import model as m

RAW = Path(__file__).resolve().parents[1] / "data" / "raw"
if not RAW.exists():
    RAW = Path(r"E:\Github\capstone project\data\raw")
MONTHS = [f"2026-0{i}" for i in range(4, 10)]


@pytest.mark.skipif(not all((RAW / f"yellow_tripdata_{x}.parquet").exists() for x in MONTHS),
                    reason="data/raw/ absent")
def test_one_step_test_mae_matches_notebook():
    panel = m.build_panel([RAW / f"yellow_tripdata_{x}.parquet" for x in MONTHS])
    pred, actual = m.one_step_predictions(m.load_model(), panel)
    assert abs(np.abs(pred - actual).mean() - 11.78) <= 0.02
