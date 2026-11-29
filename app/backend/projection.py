"""Seed loading and the recursive projection (spec sections 3-4).

The projection starts from the last 168 h of actual demand and feeds each prediction back into
the 72 h sequence and the t-168 slot. Held in memory only.
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import torch

from app.backend import model as m

log = logging.getLogger(__name__)
SEED_PATH = Path(__file__).resolve().parents[2] / "data" / "seed" / "seed.npz"
TRUST_HORIZON_HOURS = 48
TZ = "America/New_York"


@dataclass
class Seed:
    hours: pd.DatetimeIndex  # naive NYC local, Apr 2026 -> seed cutoff
    actual: np.ndarray       # [H, 50] counts
    forecast: np.ndarray     # [H, 50] one-step counts, NaN for the first 168 h
    baseline: np.ndarray     # [50, 7, 24]
    zone_ids: np.ndarray     # [50]
    meta: dict


def load_seed(path: Path | str = SEED_PATH) -> Seed:
    path = Path(path)
    if not path.exists():
        raise SystemExit(f"Seed file not found: {path} (seed.npz). Rebuild it with "
                         "`uv run python -m app.prep.build_seed` (needs data/raw/ parquet files).")
    z = np.load(path)
    if list(z["zone_ids"]) != m.ZONES:
        raise SystemExit(f"Seed zone_ids in {path} do not match the model config zones; "
                         "rebuild it with `uv run python -m app.prep.build_seed`.")
    return Seed(pd.DatetimeIndex(pd.to_datetime(z["hours"])), z["actual"], z["forecast"],
                z["baseline"], z["zone_ids"], json.loads(str(z["meta"])))


def target_hour(now: pd.Timestamp) -> pd.Timestamp:
    """The projection runs to the current hour + 1."""
    return pd.Timestamp(now).floor("h") + pd.Timedelta(hours=1)


class Projector:
    """Recursive projection from the seed cutoff; `extend_to` appends steps, never rewrites."""

    def __init__(self, seed: Seed, model: m.LSTMForecaster):
        self.model = model
        self.cutoff = seed.hours[-1]
        tail = seed.actual[-m.SEASONAL_LAG:].T  # (50, 168)
        self._scaled = torch.from_numpy(m.scale(tail))
        self._cal = torch.from_numpy(m.calendar_features(seed.hours[-m.SEASONAL_LAG:]))
        self._values: list[np.ndarray] = []
        self._zones = torch.arange(len(m.ZONES))

    @property
    def hours(self) -> pd.DatetimeIndex:
        return pd.date_range(self.cutoff + pd.Timedelta(hours=1), periods=len(self._values), freq="h")

    @property
    def end(self) -> pd.Timestamp:
        return self.cutoff + pd.Timedelta(hours=len(self._values))

    @property
    def values(self) -> np.ndarray:
        """[steps, 50] projected counts."""
        return np.stack(self._values) if self._values else np.zeros((0, len(m.ZONES)), np.float32)

    def extend_to(self, end: pd.Timestamp) -> None:
        n = int((pd.Timestamp(end) - self.end) / pd.Timedelta(hours=1))
        if n <= 0:
            return
        new = pd.date_range(self.end + pd.Timedelta(hours=1), periods=n, freq="h")
        T0 = self._scaled.shape[1]
        self._cal = torch.cat([self._cal, torch.from_numpy(m.calendar_features(new))])
        self._scaled = torch.cat([self._scaled, torch.zeros(len(m.ZONES), n)], 1)
        log.info("projection: %d steps %s -> %s", n, new[0], new[-1])
        for i in range(n):
            t = T0 + i
            out = m.predict_scaled(self.model, self._scaled, self._cal, self._zones,
                                   torch.full((len(m.ZONES),), t, dtype=torch.long))
            self._scaled[:, t] = torch.from_numpy(out)
            self._values.append(m.unscale(out).astype(np.float32))
            if (i + 1) % 200 == 0:
                log.info("projection: %d/%d steps", i + 1, n)
        log.info("projection ready to %s", self.end)
