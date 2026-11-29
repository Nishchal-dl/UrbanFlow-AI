# UrbanFlow-AI live forecast dashboard

A local demo that projects hourly NYC yellow-taxi pickups for the 50 modelled zones, from the
committed seed (`data/seed/seed.npz`, seed cutoff 2026-09-30 23:00) up to the current hour.

## Run

From the repo root (needs [uv](https://docs.astral.sh/uv/) and Python >= 3.11):

1. `uv sync`
2. `uv run uvicorn app.backend.main:app --port 8000`
3. Open <http://localhost:8000>

After `uv sync` the backend needs no network access: the model and seed are local. The page
loads Chart.js from cdn.jsdelivr.net, so the browser needs it (or a cached copy). Startup projects roughly 1,400 hours from the seed cutoff, which takes about 30-60 s on first launch.
If port 8000 is busy, pass another `--port`.

Tests: `uv run pytest` (add `-m "not slow"` to skip the ~1 min back-test).

## Optional: rebuild the seed

Only needed if you want to regenerate `data/seed/seed.npz`. Put
`yellow_tripdata_2026-04.parquet` ... `yellow_tripdata_2026-09.parquet` in `data/raw/`, then run:

    uv run python -m app.prep.build_seed

## What to keep in mind when reading the chart

- **Trust horizon: 48 h.** In the back-test, rolling projection MAE first exceeded the baseline at
  58 h; this was rounded down to whole days. Beyond 48 h past the seed cutoff the projection is
  still drawn but shaded as discounted. It under-predicts steadily rather than collapsing.
- **Baseline gap.** The baseline is a zone x day-of-week x hour mean of the Apr-Sep 2026
  actuals: a recent-months proxy that is in-sample for the charted period. The notebook's
  training-month baseline (2024-01 to 2025-09, test MAE 18.02) was not saved, so it is not used.
