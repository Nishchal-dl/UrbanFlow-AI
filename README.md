# UrbanFlow AI: Hourly zone-level taxi demand forecasting

This project is part of the AAI-590 Capstone course in the Applied Artificial Intelligence Program at the University of San Diego.

## Installation

The analysis notebook and the dashboard run in different environments.

### Notebook

1. Open `notebooks/UrbanFlow_AI_End_to_End.ipynb` in Google Colab and select a GPU runtime. The team developed it on a T4 GPU.
2. Run all cells in order. The first section installs the dependencies. It then downloads the NYC TLC yellow taxi Parquet files for January 2024 through September 2026 and the taxi zone lookup table.
3. The notebook writes figures, result tables, and the trained model weights to `urbanflow_outputs/`.

### Live forecast dashboard

The dashboard in `app/` needs Python 3.11 or later and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run uvicorn app.backend.main:app --port 8000
```

Then open <http://localhost:8000>. The repository includes the trained model and the data seed, so the dashboard needs no data download. See [app/README.md](app/README.md) for details.

### Tests

```bash
uv run pytest                # full suite
uv run pytest -m "not slow"  # skip the long back-test
```

## Objectives

UrbanFlow AI forecasts the number of yellow taxi pickups in each New York City taxi zone during the next hour. Taxi demand changes by location, hour, weekday, and season. Uneven demand makes it hard to position fleets and raises passenger wait times.

The research question is how accurately machine learning can predict hourly, zone-level taxi pickup demand from historical trip records and temporal patterns.

The project delivers a reproducible forecasting pipeline and an interactive dashboard that projects hourly demand per zone. Fleet managers, dispatch analysts, and transportation planners can use it to support decisions. It does not dispatch vehicles, and it forecasts demand, not road congestion.

## Contributors

AAI-590 Group 2:

- Richa Arun Kumar Jha
- Prashant Khare
- Nishchal P

## Methods used

- Data manipulation and cleaning
- Exploratory data analysis and data visualization
- Time series forecasting
- Feature engineering
- Machine learning with ridge regression, Random Forest, and gradient-boosted trees
- Deep learning with an LSTM built from scratch in PyTorch
- Hyperparameter optimization by random search
- Error analysis

## Technologies

- Python with pandas, NumPy, PyArrow, scikit-learn, PyTorch, Matplotlib, and holidays
- Jupyter Notebook and Google Colab
- FastAPI and Uvicorn for the dashboard backend
- JavaScript, HTML, CSS, and Chart.js for the dashboard frontend
- pytest and the Node test runner for tests
- uv for environment and dependency management

## Project description

### Dataset

The team used the NYC Taxi and Limousine Commission (TLC) yellow taxi trip records. The TLC publishes one Parquet file per month. The project uses every month from January 2024 through September 2026, which is 33 files and about 123.5 million trips. Each row is one completed trip. It has pickup and drop-off timestamps and zones, passenger count, distance, rate code, payment type, and fare components. The 2024 files have 19 fields and the 2026 files have 21. The TLC taxi zone lookup maps each of the 265 zone IDs to a zone name and borough. The model uses only pickup time and pickup zone. The team used the other fields to screen data quality.

### Target

The pipeline counts trips per zone per clock hour. Modeling covers the 50 zones with the most pickups. Given all data up to the end of hour *t*, the model predicts pickups in each zone during hour *t* + 1.

### Hypothesis

Models that combine recent demand history with temporal and spatial features will be more accurate than historical-average forecasts.

### Notebook sections

| Project element | Notebook section |
|---|---|
| Data cleaning | 2 Loading and quality screening, 3 Cleaning rules |
| Exploratory data analysis | 4 Monthly volume, spatial concentration, daily and weekly cycles, autocorrelation |
| Model and pipeline design | 5 Chronological split, 6 Feature engineering, 7 Baselines, 8 LSTM architecture |
| Model training | 8.1 Initial training run |
| Model optimization | 9 Hyperparameter random search |
| Model analysis and discussion | 10 Final model, test evaluation, error analysis |

The notebook processes one month at a time to limit memory use. Cleaning removes only records whose pickup time or zone is unreliable. These are records with a timestamp outside the file's month, records in unknown zones 264 and 265, and records with zero or negative duration. Cleaning removes at most 1.8% of trips in any month.

### Data splits

The splits follow time order, so no future data reaches training. Training covers January 2024 through September 2025. Validation covers October 2025 through March 2026. Testing covers April 2026 through September 2026.

### Results

Test set error, in pickups per zone-hour:

| Model | MAE | RMSE | WAPE % |
|---|---|---|---|
| Persistence, lag 1 | 21.77 | 34.86 | 23.83 |
| Seasonal naive, lag 168 | 19.25 | 33.69 | 21.07 |
| Historical average | 18.02 | 30.61 | 19.72 |
| Ridge regression | 15.13 | 26.06 | 16.56 |
| Random Forest | 12.80 | 21.62 | 14.01 |
| Gradient-boosted trees | 12.46 | 21.04 | 13.64 |
| LSTM, default configuration | 12.07 | 20.52 | 13.22 |
| LSTM, tuned | 11.77 | 19.61 | 12.89 |

The tuned LSTM reads a 72-hour window and has 3 layers of 128 hidden units, about 355,000 parameters. Its MAE is 35% lower than the historical-average baseline, which supports the hypothesis.

### Challenges

More than 100 million rows do not fit in memory at once, so the notebook loads one month at a time. Up to 31% of trips in a month arrive with a reduced set of fields. The team kept these trips because their pickup time and zone are valid. In the dashboard, the error of the rolling multi-step projection grows with the horizon. The dashboard therefore shades forecasts more than 48 hours past the seed cutoff as discounted.

## Repository files

| Path | Description |
|---|---|
| `README.md` | Project overview, setup, and file list. |
| `pyproject.toml`, `uv.lock` | Python project definition and locked dependencies for the dashboard and tests. |
| `GLOSSARY.md` | Definitions of project terms such as zone, seed cutoff, projection, trust horizon, and baseline. |
| `notebooks/UrbanFlow_AI_End_to_End.ipynb` | Main analysis notebook. It covers data download, cleaning, EDA, feature engineering, baselines, LSTM training, hyperparameter search, and test evaluation. |
| `urbanflow_outputs/figures/` | Figures from the notebook for monthly volume, zone concentration, hourly profile, day-of-week heatmap, autocorrelation, training curves, and test forecasts. |
| `urbanflow_outputs/results/model_comparison.csv` | Validation and test MAE, RMSE, and WAPE for all baselines and models. |
| `urbanflow_outputs/results/lstm_random_search.csv` | Configurations and scores from the hyperparameter random search. |
| `urbanflow_outputs/results/lstm_best_config.json` | Best LSTM configuration, normalization constants, modeled zones, and split months. |
| `urbanflow_outputs/results/lstm_best.pt` | Trained weights of the tuned LSTM. |
| `urbanflow_outputs/results/lstm_initial_training_log.csv`, `lstm_final_training_log.csv` | Training and validation loss per epoch for the initial and final runs. |
| `urbanflow_outputs/results/test_mae_by_group.csv` | Test MAE of the main models by test month and by zone demand tier. |
| `urbanflow_outputs/results/data_quality_by_month.csv` | Monthly data quality checks from the cleaning step. |
| `app/README.md` | How to run and read the live forecast dashboard. |
| `app/backend/main.py` | FastAPI app that serves the dashboard and the forecast API endpoints. |
| `app/backend/model.py` | LSTM model definition. It loads the trained weights and configuration. |
| `app/backend/projection.py` | Rolling projection, one hour at a time, from the seed cutoff to the current hour. |
| `drafts/` | PDF drafts of the weekly report sections and the full report. |
| `reference/AAI590 Capstone Project Template.docx` | Course report template. |
