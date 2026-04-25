# 04 — Trading Risk & Price Forecasting (BLUEPRINT)

> **Business unit:** Commercial / Trading / Risk Management
> **Stakeholders:** Head of Trading, CRO, Market Risk, Commercial Strategy
> **Reference operators:** Shell Trading (Houston), BP IST, ConocoPhillips Marketing,
> Vitol, Trafigura

---

## 1. Business problem

A Houston-based commercial trading desk runs concurrent exposures to:

- WTI crude (front-month and curve)
- Henry Hub natural gas
- Gasoline (RBOB) and ULSD distillate cracks
- LNG and ULSD differentials

The trading P&L swings $10 – $40 MM/day on this book. Three persistent
analytics gaps:

1. **Volatility forecasts** for risk limits (VaR, ES) drift from realised vol —
   GARCH(1,1) is industry-standard but rarely productionised on commodity desks.
2. **Hedge ratio mis-specification** — operators often hedge crude with
   constant-tick hedge ratios when dynamic OLS hedge ratios reduce variance
   by 25 – 40 %.
3. **Price forecasting** is gut-feel above the desk lead — ARIMA / SARIMAX +
   regime-switching + macro-feature gradient boosting outperform on 1 – 21 day
   horizons.

> **Target impact:** **12 – 25 % reduction in VaR limit breaches**, plus
> **$5 – $15 MM / yr** of variance reduction on the hedge book.

---

## 2. Data architecture

```
ICE / CME settlements      ──► Bronze (csv → fact_market_close)
EIA weekly inventories     ──► fact_eia_weekly
Refinery & rig counts      ──► fact_macro_indicator
Pipeline flow imbalances   ──► fact_flow_imbalance
                                              ↓
                                   Silver: log returns, term-structure
                                              ↓
                                   Gold:   fact_volatility_forecast,
                                           fact_price_forecast,
                                           fact_var_es,
                                           mv_risk_dashboard
```

---

## 3. PostgreSQL schema (DDL in `sql/01_schema.sql`)

| Table | Grain |
|---|---|
| `dim_instrument` | (symbol, contract_month) |
| `fact_market_close` | (instrument × trade_date) |
| `fact_eia_weekly` | (series_id × week_ending) |
| `fact_macro_indicator` | (series × date) |
| `fact_volatility_forecast` | (instrument × forecast_date × horizon) |
| `fact_price_forecast` | (instrument × forecast_date × horizon × model) |
| `fact_var_es` | (book × date) |

---

## 4. Highlight SQL (sample in `sql/02_analytics_queries.sql`)

- Log-returns and rolling realised vol via window functions
- Term-structure z-score (Z(contract M+1 – M) over rolling 252d mean/std)
- Inventory shock → price reaction event study, lateral join to next 5 days
- VaR back-test: count breach days over rolling window, with binomial p-value

---

## 5. Python pipeline (`pipelines/`)

```
config.py
logger.py
db.py
ingest_market.py     — ICE/CME parsers; EIA weekly XML; macro CSVs
features.py          — log returns, realised vol, EWMA, term structure
volatility.py        — GARCH(1,1), GJR-GARCH via `arch` library
price_forecast.py    — ARIMA, SARIMAX with EIA inventory exog;
                       gradient boosting on engineered features
hedge_ratio.py       — rolling OLS / Kalman filter dynamic hedge ratio
risk.py              — historical VaR, parametric VaR, ES, back-tests
orchestrator.py      — daily run: ingest → features → models → write gold
```

---

## 6. Models / techniques

| Model | Library | Role |
|---|---|---|
| **GARCH(1,1) / GJR-GARCH** | `arch` | conditional volatility forecast |
| **SARIMAX (with exog EIA)** | `statsmodels` | medium-horizon price |
| **Gradient Boosting (LightGBM)** | `lightgbm` | macro-feature short-horizon |
| **Kalman filter hedge ratio** | `pykalman` / numpy | dynamic hedging |
| **Historical & parametric VaR** | numpy / scipy | risk limits |

Validation: rolling out-of-sample with walk-forward; primary metric =
**Diebold-Mariano** test vs random-walk baseline.

---

## 7. KPIs

| KPI | Target |
|---|---|
| 1d 99% VaR coverage (Kupiec test) | accept @ p > 0.10 |
| Hedge variance reduction vs constant ratio | > 25 % |
| Vol-forecast MSE vs 30d realised | < 30 % of variance |
| Price-forecast skill (DM vs RW) | p < 0.05 at h ≤ 5 |

---

## 8. Executive summary

> A trading-risk analytics product ingests daily ICE/CME settlements, EIA
> weekly inventories, and macro indicators into PostgreSQL; computes log-return
> features, GARCH(1,1) conditional volatility, SARIMAX + LightGBM price
> forecasts, and dynamic Kalman hedge ratios. Risk outputs (VaR, ES) are
> back-tested with Kupiec and Christoffersen tests and surfaced through a
> Streamlit risk dashboard. Estimated impact: **12 – 25 % reduction in VaR
> limit breaches** and **$5 – $15 MM / year** of hedge-book variance reduction
> for a mid-sized Houston commercial trading desk.
