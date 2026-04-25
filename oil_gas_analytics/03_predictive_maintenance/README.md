# 03 — Predictive Maintenance & Equipment Failure Detection (BLUEPRINT)

> **Business unit:** Drilling & Refining Equipment Reliability
> **Stakeholders:** VP Operations, Reliability Engineer, Plant Manager, Drilling Superintendent
> **Reference operators:** Halliburton, SLB, ExxonMobil Baytown, Phillips 66 Sweeny

---

## 1. Business problem

Unplanned downtime on drilling rigs and refinery rotating equipment costs
Gulf-Coast operators **$50k – $250k per hour** depending on the unit. Failure
modes that *can* be detected hours-to-days in advance from sensor data:

- Top-drive motor bearing wear (vibration RMS, temp delta)
- Mud pump fluid-end washouts (discharge pressure variance)
- Refinery centrifugal pump cavitation (vibration FFT, suction pressure)
- Heat-exchanger fouling (ΔT vs flow ratio drift)
- Compressor surge precursors (suction/discharge pressure gap)

> **Target impact:** **$20 – $80 MM / year** of avoided unplanned downtime
> across a 6-rig drilling fleet + 1 refinery (300-kbpd).

---

## 2. Data architecture

```
SCADA / OSIsoft PI ──► Kafka  ──► Bronze (PostgreSQL TimescaleDB-style hypertable)
Maximo work orders ──► CSV    ──► fact_work_order
                              │
                              ▼
                       Silver: fact_sensor_minute, fact_event_window
                              │
                              ▼
                       Gold:   fact_anomaly_score, fact_failure_prediction,
                               mv_equipment_health
                              │
                              ▼
                       Streamlit health dashboard, paging via PagerDuty
```

Sensors arrive at 1-second resolution but are downsampled to 1-minute means +
mins/maxes/std. Hypertable partitioning is by week.

---

## 3. PostgreSQL schema (DDL in `sql/01_schema.sql`)

| Table | Grain | Notes |
|---|---|---|
| `dim_asset` | piece of equipment | top-drive, pump, compressor, HX |
| `dim_sensor` | sensor tag | PI tag, units, sample rate |
| `fact_sensor_minute` | (sensor × minute) | hypertable, weekly partitions |
| `fact_event_window` | (asset × window_id) | engineered features over 60-min windows |
| `fact_work_order` | (asset × wo_id) | failure label + repair cost |
| `fact_failure_prediction` | (asset × score_date) | prob(failure within 7d) |

`fact_sensor_minute` is partitioned by week with BRIN(`ts`) and a btree on
`(sensor_id, ts DESC)`. Use `TimescaleDB` extension if available.

---

## 4. Highlight SQL (sample in `sql/02_analytics_queries.sql`)

- **Welch FFT power bands** in PL/pgSQL UDF (or pure Python in pipeline)
- **Mahalanobis distance** of latest reading vs rolling 30-day mean / cov
- **Time-to-failure label** generation via `LATERAL` join to next work order
- **Run-length encoding** of alarm states with `ROW_NUMBER` islands trick

---

## 5. Python pipeline (`pipelines/`)

```
config.py
logger.py
db.py
ingest_pi.py        — PI Web API → bronze (using `requests` + retry)
features.py         — sliding 60-min windows: mean, std, RMS, kurtosis, FFT bands
labels.py           — join sensor windows with work orders, mark failures
train.py            — XGBoost classifier; RandomForest baseline; SHAP explainability
score.py            — daily scoring batch → fact_failure_prediction
serve.py            — FastAPI inference endpoint for real-time SCADA hooks
```

---

## 6. Models / techniques

| Layer | Technique | Library | Output |
|---|---|---|---|
| Unsupervised anomaly | IsolationForest, OneClassSVM | sklearn | streaming alarm score |
| Supervised failure | Gradient Boosted Trees (XGBoost) | xgboost | P(failure < 7d) |
| Explainability | SHAP TreeExplainer | shap | top contributing tags per alarm |
| Spectral analysis | Welch PSD, FFT band energy | scipy | bearing fault detection |

Model evaluation: time-series CV with **`TimeSeriesSplit`**, primary metric is
**precision @ recall = 0.8** (operations team will not chase low-precision
alarms).

---

## 7. KPIs

| KPI | Target |
|---|---|
| Unplanned downtime hours / 1000 op-hours | < 4 |
| Mean time-to-detect failure (hrs) | > 24 |
| Alarm precision @ recall 0.8 | > 0.55 |
| Repair cost avoided ($) | > $20 MM / yr |

---

## 8. Executive summary

> A predictive-maintenance analytics product ingests OSIsoft PI sensor data and
> Maximo work orders into a partitioned PostgreSQL store; engineers 60-minute
> rolling features (mean, RMS, FFT bands, Mahalanobis distance); and trains
> XGBoost classifiers per asset class (top-drive, mud pump, centrifugal pump,
> heat exchanger) to predict failure within a 7-day horizon. SHAP explanations
> attach to each alarm so reliability engineers get actionable tag-level
> guidance. Estimated impact: **$20 – $80 MM / yr** of avoided unplanned
> downtime across a 6-rig fleet + 300-kbpd refinery.
