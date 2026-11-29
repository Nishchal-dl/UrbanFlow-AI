"""One-off builder for data/seed/seed.npz (spec section 3). Offline; reads data/raw/ Apr-Sep 2026.

Run: uv run python -m app.prep.build_seed
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from app.backend import model as m

ROOT = Path(__file__).resolve().parents[2]
MONTHS = [f"2026-{i:02d}" for i in range(4, 10)]
SEED_CUTOFF = "2026-09-30T23:00"
OUT = ROOT / "data" / "seed" / "seed.npz"


def build(raw_dir: Path | str = ROOT / "data" / "raw", out: Path | str = OUT) -> Path:
    raw_dir, out = Path(raw_dir), Path(out)
    files = [raw_dir / f"yellow_tripdata_{x}.parquet" for x in MONTHS]
    panel = m.build_panel(files)
    assert panel.hours[-1].strftime("%Y-%m-%dT%H:%M") == SEED_CUTOFF
    model_path = m.RESULTS / "lstm_best.pt"

    actual = panel.counts.T  # [H, 50]
    pred, _ = m.one_step_predictions(m.load_model(model_path), panel)
    forecast = np.full(actual.shape, np.nan, np.float32)
    forecast[m.SEASONAL_LAG:] = pred.reshape(len(m.ZONES), -1).T

    dow, hr = panel.hours.day_of_week.to_numpy(), panel.hours.hour.to_numpy()
    baseline = np.zeros((len(m.ZONES), 7, 24), np.float32)
    for d in range(7):
        for h in range(24):
            baseline[:, d, h] = actual[(dow == d) & (hr == h)].mean(0)

    meta = {
        "seed_cutoff": SEED_CUTOFF,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        # No network access: ETags are unknown locally and kept as null (provenance only).
        "source_files": [{"name": f.name, "etag": None, "size": f.stat().st_size} for f in files],
        "model_sha256": hashlib.sha256(model_path.read_bytes()).hexdigest(),
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        out,
        hours=np.array(panel.hours.strftime("%Y-%m-%dT%H:%M"), dtype="U16"),
        actual=actual.astype(np.float32),
        forecast=forecast,
        baseline=baseline,
        zone_ids=np.array(m.ZONES, dtype=np.int32),
        meta=np.array(json.dumps(meta)),
    )
    return out


if __name__ == "__main__":
    import sys
    print(f"wrote {build(*sys.argv[1:2])}")  # optional arg: raw dir (default data/raw/)
