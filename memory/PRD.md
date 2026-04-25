# Houston Oil & Gas Analytics Portfolio — PRD

## Original problem statement
Design 4 production-grade end-to-end analytics projects for Houston oil & gas operators:
1. Production Optimization & Decline Curve Analysis (FLAGSHIP)
2. Supply Chain & Logistics Optimization (blueprint)
3. Predictive Maintenance & Equipment Failure Detection (blueprint)
4. Trading Risk & Price Forecasting (blueprint)

## User choices (verbatim)
- Output: actual working code repos (Python + PostgreSQL + notebooks)
- Data: synthetic/simulated realistic O&G data
- Visualization: interactive dashboards for non-technical stakeholders
- Depth: 1 flagship deeply built + 3 blueprints, runnable on MacBook Air M5 16GB
- ML scope: real models trained on synthetic data, senior level
- Stack: Python 3.11 venv, PostgreSQL via Docker Compose, Jupyter notebooks
- Flagship: Production Optimization & Decline Curve Analysis (Arps curves)

## Architecture
- /app/oil_gas_analytics/ — root repo
- docker-compose.yml — Postgres 16 on port 5544
- Makefile — setup | seed | schema | analyze | dashboard | notebook | test
- Flagship project: full DDL, ETL, Arps DCA, IsolationForest anomaly, KMeans tier, Streamlit dashboard
- 3 blueprints: full SQL DDL, sample analytics queries, README design docs, skeleton Python modules

## Implemented (Jan 2026)
- Master README + BUSINESS_IMPACT.md (exec narrative)
- docker-compose.yml + Makefile + .env.example
- Flagship 01_production_optimization (FULL):
  - schema.sql with range-partitioned fact_daily_production + BRIN/partial indexes
  - 02_views.sql with rolling 30d, latest decline fit lateral, action list, mv_exec_kpis
  - 03_analytics_queries.sql (5 senior-level queries: window fns, regr_*, NTILE, percentile_cont, lateral)
  - pipelines/ (config, logger, db, ingest, transform, orchestrator) — production-grade Python
  - data/generate_synthetic.py — 250 wells × 5y synthetic Permian/Eagle Ford
  - models/decline_curves.py (Arps NLS + AIC selection + 30y EUR), anomaly_detection.py (IsolationForest), well_segmentation.py (KMeans)
  - dashboard/app.py — Streamlit + Plotly executive dashboard with 5 KPI cards + 4 tabs
  - 3 Jupyter notebooks (EDA, DCA, business insights)
  - tests/test_decline_curves.py — 3 pytest tests, all PASSING
- Blueprints 02 / 03 / 04: README + DDL + analytics queries + 1 representative Python module
  - 02_supply_chain_logistics: pipeline/refinery schema + utilisation/turnover/slate alignment SQL + MILP skeleton
  - 03_predictive_maintenance: sensor/work_order schema + Mahalanobis/run-length SQL + Welch-FFT feature module
  - 04_trading_risk: market data schema + log-returns/term-structure/event-study SQL + GARCH(1,1) skeleton

## Validation
- pytest 3/3 PASSED on Arps curve fitting kernel
- All Python compiles cleanly
- importlib + python -m work despite digit-prefixed package names
- Lint: only stylistic E401/E701/E702 in notebooks (acceptable)

## Backlog / future
- Wire up CI for pytest on push
- Add geospatial map (lat/lon) to dashboard
- Productionise blueprints 02–04 to runnable status
- Replace synthetic with real EIA / Texas RRC data sources
