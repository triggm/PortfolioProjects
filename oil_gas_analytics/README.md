# Houston Oil & Gas Analytics Portfolio

> Four production-grade end-to-end analytics projects targeting the most critical business
> problems faced by upstream, midstream, and trading operations on the U.S. Gulf Coast.
>
> **Senior Data Analyst / Analytics Engineer portfolio** — written by an engineer who has
> shipped analytics into operations rooms in Houston, TX.

---

## Why these four projects

The Permian, Eagle Ford, and offshore GoM operators headquartered in Houston run
on four recurring analytics workloads. Each project below maps 1:1 to a real
business unit P&L and uses the data sources you would actually find inside an
operator (SCADA, WellView, OSIsoft PI, Maximo, ICE/CME tick data, TMS pipeline
nominations, ERP work orders).

| # | Project | Business Unit | Annual Value at Stake (per 1k wells) |
|---|---------|---------------|--------------------------------------|
| 01 | **Production Optimization & Decline Curve Analysis**  *(flagship — fully built)* | Upstream / Reservoir | $40 – $120 MM uplift |
| 02 | Supply Chain & Logistics Optimization | Midstream / Trading | $15 – $35 MM cost-out |
| 03 | Predictive Maintenance & Equipment Failure Detection | Drilling / Refining | $20 – $80 MM unplanned-downtime avoidance |
| 04 | Trading Risk & Price Forecasting | Commercial / Risk | 12 – 25% reduction in VaR breaches |

---

## Repository layout

```
oil_gas_analytics/
├── README.md                          ← you are here
├── BUSINESS_IMPACT.md                 ← exec summary across all four projects
├── docker-compose.yml                 ← PostgreSQL 16 (one command to run)
├── .env.example                       ← copy to .env, edit, done
├── Makefile                           ← make setup | seed | dashboard | test
│
├── 01_production_optimization/        ← FLAGSHIP — runnable end-to-end
│   ├── README.md                      ← project README
│   ├── architecture.md                ← data architecture write-up
│   ├── requirements.txt               ← pinned deps for venv
│   ├── data/generate_synthetic.py     ← 250 wells × 5 yrs daily production
│   ├── sql/                           ← DDL, views, advanced analytics queries
│   ├── pipelines/                     ← modular Python ETL (logging, errors, types)
│   ├── models/                        ← Arps decline curves, IsolationForest, KMeans
│   ├── dashboard/app.py               ← Streamlit + Plotly executive dashboard
│   ├── notebooks/                     ← EDA, decline curve fitting, business insights
│   └── tests/                         ← pytest unit tests on the fitter
│
├── 02_supply_chain_logistics/         ← BLUEPRINT (full DDL + skeleton + design doc)
├── 03_predictive_maintenance/         ← BLUEPRINT
└── 04_trading_risk/                   ← BLUEPRINT
```

---

## Quick start (MacBook M-series, 16 GB)

```bash
# 0. Prerequisites: Docker Desktop, Python 3.11, GNU make
git clone <this-repo> oil_gas_analytics && cd oil_gas_analytics
cp .env.example .env

# 1. Spin up PostgreSQL 16 in Docker (port 5544 to avoid clashes)
docker compose up -d

# 2. Create venv, install deps, build flagship schema, generate & load synthetic data
make setup
make seed        # ~ 90 seconds on M-series; 250 wells × 5 yrs daily

# 3. Fit decline curves + score anomalies + segment wells
make analyze

# 4. Launch the executive dashboard at http://localhost:8501
make dashboard
```

To explore: `make notebook` opens Jupyter against the same DB.

---

## What "senior level" means in this repo

- **SQL** — every analytics query uses CTEs, window functions, lateral joins, or
  partitioned indexes; every read path has been EXPLAIN-checked; the schema uses
  declarative range partitioning on the production fact table.
- **Python** — strict typing (PEP 604), modular package, central config via
  `pydantic-settings`, structured `logging`, idempotent ingestion, retries on
  DB transients, dataclass-based models, pytest coverage on the math kernels.
- **Models** — Arps decline curves are fit with non-linear least squares
  (`scipy.optimize.curve_fit`) with bounds and goodness-of-fit reporting;
  underperformer detection uses an `IsolationForest` over engineered residual
  features; well tiering uses `KMeans` over normalized productivity vectors.
- **BI** — Streamlit + Plotly executive dashboard with operator-grade KPIs
  (boe/d, decline rate %/yr, EUR, ROI uplift). Designed for non-technical
  hiring managers and asset managers to interrogate live.

See [`BUSINESS_IMPACT.md`](BUSINESS_IMPACT.md) for the executive narrative.

---

## License & contact

MIT. Built for portfolio review by a hiring committee in the Houston energy corridor.
