# Architecture — Production Optimization

## Source systems (real-world mapping)

| Source                 | Vendor / Tech              | Frequency | Synthetic stand-in                |
|------------------------|----------------------------|-----------|-----------------------------------|
| SCADA daily allocations| Cygnet / Wonderware / PI   | daily     | `data/generate_synthetic.py`      |
| Well master            | Quorum WellView / Aries    | weekly    | dim_well rows                      |
| Completions            | Frac focus / WellView      | one-shot  | dim_completion rows                |
| Downtime / events      | Field-ticket app / Maximo  | daily     | injected gaps in fact table        |
| Pricing                | Argus / Platts             | daily     | static price assumption            |

## Layered storage

- **Bronze**: untouched arrival of source rows.
- **Silver**: business-rule cleaned (calendar gap-fill, allocation balancing,
  downtime adjustment).
- **Gold**: model outputs (`fact_decline_fit`, `fact_anomaly_score`,
  `dim_well_tier`) and materialized executive views.

## Scalability notes

- `fact_daily_production` uses **declarative range partitioning by year**.
  At 1k wells × 365 days × 10 years = 3.65 M rows/year/operator: partitioning
  bounds vacuum, enables partition-wise joins, and keeps indexes hot.
- Heavy analytical SQL is wrapped in **`MATERIALIZED VIEW`** with concurrent
  refresh so the dashboard reads precomputed gold data.
- Python pipeline writes via `COPY ... FROM STDIN` for ~10× speed over INSERT.

## Idempotency

- Every load uses a deterministic synthetic seed (`RANDOM_SEED=42`).
- Loaders use `INSERT ... ON CONFLICT DO NOTHING` on natural keys
  (`api14`, `(well_id, prod_date)`).
- The orchestrator is safe to rerun; downstream model tables are versioned
  by `fit_run_id` / `score_run_id`.

## Observability

- All pipeline steps emit structured logs at INFO; row counts and
  wall-clock timings logged per stage.
- Failed wells in the curve-fit stage are recorded in `fact_decline_fit`
  with `status='failed'` and a reason — never silently dropped.
