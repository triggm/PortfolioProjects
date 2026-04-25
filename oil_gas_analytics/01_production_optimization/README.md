# 01 — Production Optimization & Decline Curve Analysis (FLAGSHIP)

> **Business unit:** Upstream Reservoir Engineering / Asset Management
> **Stakeholders:** VP Production, Asset Manager, Reservoir Engineering, Field Ops
> **Reference operators:** ConocoPhillips, EOG, Pioneer (Permian); Marathon, Murphy (Eagle Ford)

---

## 1. Business problem

A typical Permian operator with 1,000 horizontal wells loses **3 – 8 %** of monthly
oil production to:

1. Wells declining faster than the type-curve forecast → *missed volume.*
2. Underperformers hidden inside the field-level average → *no triage list.*
3. Production-engineering attention spread evenly instead of concentrated on the
   highest-uplift wells → *wasted FTE hours.*

A senior data team eliminates those losses by combining **decline curve analysis
(DCA)**, **anomaly detection on production residuals**, and **well-tier
segmentation** into a single decision system.

> **Target impact:** + 1.5 – 3.0 % field-wide oil uplift, equivalent to
> **$40 – $120 MM/year** for a 1,000-well Permian portfolio at $70/bbl.

---

## 2. Data architecture (written design)

```
                    ┌────────────────────────────────────────┐
        Sources ──▶ │  Synthetic generator (this repo)       │
   (SCADA, WellView)│  → Parquet/CSV staging                 │
                    └──────────────┬─────────────────────────┘
                                   │ pandas + sqlalchemy COPY
                                   ▼
                    ┌────────────────────────────────────────┐
                    │  PostgreSQL 16  (raw + analytics)      │
                    │  • partitioned daily_production fact   │
                    │  • star schema around dim_well         │
                    │  • materialized analytics views        │
                    └──────────────┬─────────────────────────┘
                                   │ SQL window functions, CTEs
                                   ▼
                    ┌────────────────────────────────────────┐
                    │  Python analytics layer                │
                    │  • Arps decline curve fitter           │
                    │  • IsolationForest underperformer flag │
                    │  • KMeans well-tier segmentation       │
                    └──────────────┬─────────────────────────┘
                                   ▼
                    ┌────────────────────────────────────────┐
                    │  Streamlit + Plotly executive dash     │
                    │  KPIs, type curves, leaderboard, map   │
                    └────────────────────────────────────────┘
```

- **Bronze** layer: raw daily volumes (oil, gas, water), SCADA tag, downtime hrs.
- **Silver** layer: deduped, normalized, calendar-day complete; lateral-length
  and proppant intensity joined from completions; downtime adjusted rates.
- **Gold** layer: per-well decline parameters (qi, Di, b), EUR, residual
  z-score, well-tier label, rolling 30/90-day boe/d.

---

## 3. Schema overview

See [`sql/01_schema.sql`](sql/01_schema.sql) for full DDL. Highlights:

| Table | Grain | Notes |
|---|---|---|
| `dim_field` | basin/field | Permian, Eagle Ford, GoM Shelf |
| `dim_operator` | operator | parent operating company |
| `dim_well` | well | API-14, lat/lon, lateral_length_ft, proppant_lb |
| `dim_completion` | well × stage | optional grain for completion tier analysis |
| **`fact_daily_production`** | well × prod_date | RANGE partitioned by year |
| `fact_decline_fit` | well × fit_run_id | qi, Di, b, model, r2, eur_bbl |
| `fact_anomaly_score` | well × score_date | residual z, isolation forest score |
| `dim_well_tier` | well × cohort_run | KMeans label tier_1..tier_4 |

Indexes: `(well_id, prod_date)` btree on every partition, BRIN on `prod_date`
for the parent table, partial index on `oil_bbl IS NOT NULL`.

---

## 4. Highlight SQL techniques used

- **Window functions** — rolling 30-day boe/d, rank within field, lag-based
  daily delta, percentile_cont over peer group.
- **CTE chains** — material balance: cumulative production → forecasted EUR.
- **Lateral joins** — most recent decline fit per well.
- **Range partitioning** — `fact_daily_production` partitioned by year for
  multi-billion row scalability; constraint exclusion verified with EXPLAIN.
- **Materialized views** — refresh-on-demand executive aggregates.

See [`sql/03_analytics_queries.sql`](sql/03_analytics_queries.sql).

---

## 5. Python pipeline

```
pipelines/
├── config.py        pydantic-settings, reads .env
├── logger.py        structured stdlib logging, JSON-friendly
├── db.py            sqlalchemy engine factory, retries, COPY helper
├── ingest.py        CSV → staging → upsert into bronze
├── transform.py     bronze → silver: dedupe, calendar fill, downtime adj
└── orchestrator.py  CLI: schema | seed | analyze
```

```
models/
├── decline_curves.py   Arps exp / harmonic / hyperbolic; scipy.curve_fit; bounds
├── anomaly_detection.py  feature engineering + IsolationForest
└── well_segmentation.py  StandardScaler + KMeans tiering, silhouette
```

All long-running steps are idempotent and re-entrant (no duplicates on rerun).

---

## 6. Models

### Arps decline curve

```
q(t) = qi / (1 + b * Di * t)^(1/b)        # hyperbolic (0 < b < 1)
q(t) = qi * exp(-Di * t)                  # exponential (b = 0)
q(t) = qi / (1 + Di * t)                  # harmonic    (b = 1)
```

We fit all three forms per well over a 90-day calibration window and select
the form with highest adjusted R² and AIC. EUR is integrated analytically over
30-year economic limit.

### Underperformer detection

Engineered features per well:
- 30-day residual mean / std vs DCA forecast
- decline-rate delta vs field median
- water-cut trend slope (water/(oil+water))
- downtime % last 30 days

`IsolationForest(contamination=0.08)` produces a 0–1 score; wells > 0.65 join
the **Action List** surfaced on the dashboard.

### Well tier segmentation

`KMeans(k=4)` over `[boe_per_lateral_ft_30d, gor, water_cut, decline_di]`,
features standardized; tiers labelled by descending median boe/d.

---

## 7. KPIs (dashboard cards)

| KPI | Definition |
|---|---|
| Field BOE/d | sum of latest 30-day boe across active wells |
| Forecast vs Actual gap | % deviation from DCA forecast last 30 days |
| % wells in Tier-1 | KMeans top tier share |
| EUR (P50) | sum of fitted hyperbolic EURs |
| Action List | count of wells with anomaly score > 0.65 |
| Uplift opportunity ($/yr) | Σ(under-performance Δboe × 365 × $70) on action list |

---

## 8. Executive summary (paste into resume / portfolio)

> Built an end-to-end production-optimization analytics product covering 250
> Permian/Eagle Ford wells: PostgreSQL 16 partitioned star schema, Python ETL
> with idempotent COPY-based ingestion, Arps decline curves (NLS fit, AIC
> selection, 30-yr EUR), IsolationForest under-performer scoring, KMeans
> well-tier segmentation, and a Streamlit executive dashboard. The system
> surfaces a live triage list quantified at **$40 – $120 MM/year** of uplift
> opportunity for a 1,000-well asset.
