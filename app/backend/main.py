"""FastAPI app: loads the seed and weights, projects to now + 1 h before serving, then extends hourly.

Run: uv run uvicorn app.backend.main:app --port 8000
"""
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager, suppress

import pandas as pd
from fastapi import FastAPI

from app.backend import model as m
from app.backend import projection as pj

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
