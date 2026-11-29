"""Shared cleaning, panel, feature, scaling and model code (see the feature reference).

Used by both the prep script and the backend so they agree exactly with the notebook.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import holidays
import numpy as np
import pandas as pd
import torch
import torch.nn as nn

RESULTS = Path(__file__).resolve().parents[2] / "urbanflow_outputs" / "results"
CONFIG = json.loads((RESULTS / "lstm_best_config.json").read_text())
MU: float = CONFIG["train_log1p_mean"]
SD: float = CONFIG["train_log1p_sd"]
ZONES: list[int] = CONFIG["zones"]
W = 72
SEASONAL_LAG = 168
UNKNOWN_ZONES = (264, 265)
_COLS = ["tpep_pickup_datetime", "tpep_dropoff_datetime", "PULocationID"]


def clean_month(df: pd.DataFrame, month: str) -> pd.DataFrame:
    """Keep trips picked up in `month` (YYYY-MM), known zone, positive duration."""
    p = pd.Period(month)
    pu = df.tpep_pickup_datetime
    keep = ((pu.dt.year == p.year) & (pu.dt.month == p.month)
            & ~df.PULocationID.isin(UNKNOWN_ZONES)
            & ((df.tpep_dropoff_datetime - pu).dt.total_seconds() > 0))
    return df[keep]


@dataclass
class Panel:
    hours: pd.DatetimeIndex  # naive NYC local, hourly
    counts: np.ndarray       # (50 zones in ZONES order, len(hours)) float32


def build_panel(files: list[Path | str]) -> Panel:
    """Hourly zone demand panel from monthly `yellow_tripdata_YYYY-MM.parquet` files."""
    files = sorted(Path(f) for f in files)
    months = [f.stem.rsplit("_", 1)[-1] for f in files]
    parts = []
    for f, m in zip(files, months):
        d = clean_month(pd.read_parquet(f, columns=_COLS), m)
        parts.append(d.groupby([d.PULocationID, d.tpep_pickup_datetime.dt.floor("h")]).size())
    hours = pd.date_range(f"{months[0]}-01", pd.Period(months[-1]).end_time.floor("h"), freq="h")
    counts = (pd.concat(parts).unstack(1).reindex(index=ZONES, columns=hours)
              .fillna(0).to_numpy(np.float32))
    return Panel(hours, counts)


def calendar_features(hours: pd.DatetimeIndex) -> np.ndarray:
    """(len(hours), 8) float32 calendar features; holidays computed over the hours' own years."""
    h, dw, mo = hours.hour.to_numpy(), hours.day_of_week.to_numpy(), hours.month.to_numpy()
    us = holidays.US(years=sorted(set(hours.year)))
    hol = np.array([d in us for d in hours.date], dtype=np.float32)
    return np.stack([np.sin(2 * np.pi * h / 24), np.cos(2 * np.pi * h / 24),
                     np.sin(2 * np.pi * dw / 7), np.cos(2 * np.pi * dw / 7),
                     (dw >= 5) * 1.0, hol,
                     np.sin(2 * np.pi * (mo - 1) / 12), np.cos(2 * np.pi * (mo - 1) / 12)],
                    1).astype(np.float32)


def scale(counts: np.ndarray) -> np.ndarray:
    return ((np.log1p(counts) - MU) / SD).astype(np.float32)


def unscale(out: np.ndarray) -> np.ndarray:
    return np.clip(np.expm1(out * SD + MU), 0, None)


class LSTMForecaster(nn.Module):  # copied verbatim from the notebook: state_dict keys must match
    def __init__(s, n_feat=9, n_ctx=9, n_zones=len(ZONES), hidden=128, layers=3, dropout=0.0, emb=8):
        super().__init__()
        s.zone_emb = nn.Embedding(n_zones, emb)
        s.lstm = nn.LSTM(n_feat, hidden, num_layers=layers, batch_first=True,
                         dropout=dropout if layers > 1 else 0.0)
        s.head = nn.Sequential(nn.Linear(hidden + emb + n_ctx, hidden), nn.ReLU(),
                               nn.Dropout(dropout), nn.Linear(hidden, 1))

    def forward(s, seq, ctx, zone):
        _, (hh, _) = s.lstm(seq)
        return s.head(torch.cat([hh[-1], s.zone_emb(zone), ctx], 1)).squeeze(1)


def load_model(path: Path | str = RESULTS / "lstm_best.pt") -> LSTMForecaster:
    m = LSTMForecaster()
    m.load_state_dict(torch.load(path, map_location="cpu"))
    return m.eval()


def predict_scaled(model: LSTMForecaster, scaled: torch.Tensor, cal: torch.Tensor,
                   zones: torch.Tensor, targets: torch.Tensor) -> np.ndarray:
    """Scaled one-step outputs for (zone index, target hour index) pairs.

    `scaled` is (50, T) scaled demand, `cal` is (T, 8); each target needs index >= 168.
    """
    win = targets[:, None] - W + torch.arange(W)[None]
    seq = torch.cat([scaled[zones[:, None], win].unsqueeze(-1), cal[win]], -1)
    ctx = torch.cat([cal[targets], scaled[zones, targets - SEASONAL_LAG].unsqueeze(1)], 1)
    with torch.no_grad():
        return model(seq, ctx, zones).numpy()


def one_step_predictions(model: LSTMForecaster, panel: Panel, batch: int = 8192):
    """One-step-ahead counts for every zone and every hour from index 168 on: (pred, actual)."""
    ps = torch.from_numpy(scale(panel.counts))
    ct = torch.from_numpy(calendar_features(panel.hours))
    zz, tt = np.meshgrid(np.arange(len(ZONES)), np.arange(SEASONAL_LAG, len(panel.hours)), indexing="ij")
    zb, tb = torch.from_numpy(zz.ravel()).long(), torch.from_numpy(tt.ravel()).long()
    out = [predict_scaled(model, ps, ct, zb[i:i + batch], tb[i:i + batch])
           for i in range(0, len(zb), batch)]
    return unscale(np.concatenate(out)), panel.counts[zz.ravel(), tt.ravel()]
