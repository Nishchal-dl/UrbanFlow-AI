"""FastAPI app: loads the seed and weights, projects to now + 1 h before serving, then extends hourly.

Run: uv run uvicorn app.backend.main:app --port 8000
"""
from __future__ import annotations

import asyncio
import hashlib
import logging
from contextlib import asynccontextmanager, suppress
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.staticfiles import StaticFiles

from app.backend import model as m
from app.backend import projection as pj
from app.backend import zones as zn

log = logging.getLogger("uvicorn.error")
logging.getLogger(pj.__name__).setLevel(logging.INFO)


def now() -> pd.Timestamp:
    """Naive NYC local wall-clock time."""
    return pd.Timestamp.now(tz="America/New_York").tz_localize(None)


async def _hourly(projector: pj.Projector) -> None:
    while True:
        nxt = now().floor("h") + pd.Timedelta(hours=1)
        await asyncio.sleep(max((nxt - now()).total_seconds(), 0) + 1)
        await asyncio.to_thread(projector.extend_to, pj.target_hour(now()))


@asynccontextmanager
async def lifespan(app: FastAPI):
    seed = pj.load_seed()
    app.state.seed = seed
    projector = pj.Projector(seed, m.load_model())
    log.info("projecting from seed cutoff %s to %s", seed.hours[-1], pj.target_hour(now()))
    projector.extend_to(pj.target_hour(now()))  # blocks startup: serve only once done
    app.state.projector = projector
    task = asyncio.create_task(_hourly(projector))
    yield
    task.cancel()
    with suppress(asyncio.CancelledError):
        await task


app = FastAPI(title="UrbanFlow live forecast", lifespan=lifespan)
STATIC = Path(__file__).resolve().parents[1] / "static"


def _iso(t) -> str:
    return pd.Timestamp(t).isoformat()


def _list(a: np.ndarray) -> list:
    return [None if np.isnan(v) else float(v) for v in a.astype(float)]


def _zone_index(zone: str) -> int | None:
    """Column index for a zone id, or None for 'all'; 404 if unknown or unmodelled."""
    if zone == "all":
        return None
    try:
        return m.ZONES.index(int(zone))
    except ValueError:
        raise HTTPException(404, f"Unknown or unmodelled zone: {zone}") from None


def _pick(a: np.ndarray, col: int | None) -> np.ndarray:
    if col is not None:
        return a[:, col]
    out = a.sum(1)
    out[np.isnan(a).all(1)] = np.nan
    return out


def _window(request: Request) -> pd.DatetimeIndex:
    seed, proj = request.app.state.seed, request.app.state.projector
    return seed.hours.append(proj.hours)


@app.get("/api/meta")
def meta(request: Request):
    seed, proj = request.app.state.seed, request.app.state.projector
    return {
        "seed_cutoff": _iso(seed.hours[-1]),
        "trust_horizon_hours": pj.TRUST_HORIZON_HOURS,
        "model_sha256": seed.meta.get("model_sha256"),
        "seed_file": {"name": pj.SEED_PATH.name,
                      "sha256": hashlib.sha256(pj.SEED_PATH.read_bytes()).hexdigest(),
                      "generated_at": seed.meta.get("generated_at")},
        "projection_end": _iso(proj.end),
        "zones": [zn.info(z) for z in m.ZONES],
        "server_time": _iso(now()),
        "timezone": "America/New_York",
    }


@app.get("/api/series")
def series(request: Request, zone: str = "all"):
    col = _zone_index(zone)
    seed, proj = request.app.state.seed, request.app.state.projector
    H, P = len(seed.hours), len(proj.hours)
    pad = np.full(P, np.nan)
    return {
        "hours": [_iso(t) for t in _window(request)],
        "actual": _list(np.concatenate([_pick(seed.actual.astype(float), col), pad])),
        "forecast": _list(np.concatenate([_pick(seed.forecast.astype(float), col), pad])),
        "projection": _list(np.concatenate([np.full(H, np.nan),
                                            _pick(proj.values.astype(float), col)])),
    }


@app.get("/api/baseline")
def baseline(request: Request, zone: str = "all"):
    col = _zone_index(zone)
    hours = _window(request)
    b = request.app.state.seed.baseline[:, hours.day_of_week, hours.hour].T  # [T, 50]
    return {"baseline": _list(_pick(b.astype(float), col))}


@app.get("/api/hotspots")
def hotspots(request: Request, hour: datetime, n: int = Query(10, ge=1, le=50)):
    seed, proj = request.app.state.seed, request.app.state.projector
    t1 = pd.Timestamp(hour).floor("h") + pd.Timedelta(hours=1)
    if t1 <= seed.hours[-1] and t1 >= seed.hours[0]:
        i = seed.hours.get_loc(t1)
        values, actual, kind = seed.forecast[i], seed.actual[i], "forecast"
    elif seed.hours[-1] < t1 <= proj.end:
        values, actual, kind = proj.values[proj.hours.get_loc(t1)], None, "projection"
    else:
        raise HTTPException(404, f"Hour outside the window: {hour.isoformat()}")
    if np.isnan(values).all():
        raise HTTPException(404, f"No forecast for {_iso(t1)} (first week has no history)")
    rows = []
    for j in np.argsort(-np.nan_to_num(values, nan=-np.inf))[:n]:
        z = zn.info(m.ZONES[j])
        row = {"zone_id": z["id"], "zone_name": z["name"], "borough": z["borough"],
               "value": float(values[j]), "kind": kind}
        if actual is not None:
            row["actual"] = float(actual[j])
        rows.append(row)
    return rows


if STATIC.is_dir():
    app.mount("/", StaticFiles(directory=STATIC, html=True), name="static")
