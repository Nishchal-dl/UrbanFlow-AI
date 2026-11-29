# Glossary

**Zone**: One of the 265 NYC TLC taxi zones, identified by its LocationID. The spatial unit of every forecast.

**Modeled zone**: One of the 50 busiest zones the LSTM was trained on. All other zones are *unmodeled* and have no forecast.

**Demand**: Count of cleaned yellow-taxi pickups in one zone during one clock hour.

**Forecast hour**: The hour T+1 that a forecast predicts, given demand up to and including hour T.

**Selected hour**: The hour T chosen on the dashboard's time slider; the forecast shown is for the hour after it.

**Seed cutoff**: The last hour for which actual demand is available. Everything after it is projected.

**Projection**: Estimated demand for an hour after the seed cutoff, computed from earlier predictions rather than actual demand. Distinct from a forecast, which always rests on actual demand up to the hour before.

**Trust horizon**: How many hours past the seed cutoff a projection is still expected to beat the baseline. Beyond it, the projection is shown but discounted.

**Baseline**: The average demand for the same zone, day of week and hour over a set of past months. The bar any forecast or projection must beat.

**Seed file**: The fixed snapshot of actual demand, forecasts and baseline up to the seed cutoff that the dashboard starts from.
