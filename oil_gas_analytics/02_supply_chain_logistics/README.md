# 02 — Supply Chain & Logistics Optimization (BLUEPRINT)

> **Business unit:** Midstream & Trading Logistics
> **Stakeholders:** VP Logistics, Crude Scheduler, Pipeline Operations, Refinery Planner
> **Reference operators:** Enterprise Products, Energy Transfer, Phillips 66, Marathon Petroleum

---

## 1. Business problem

A Gulf-Coast refining system processing ~1 MMbpd of crude moves barrels through a
mesh of pipelines, terminals, barges, and rail. Three recurring losses:

1. **Pipeline batch sequencing** mis-aligned with refinery slate windows →
   forced light-sweet ↔ medium-sour transmix penalties of $0.40 – $1.10 / bbl.
2. **Tank-bottoms / linefill stranded inventory** at marine terminals (Houston,
   Corpus, Beaumont) tying up working capital at $70+/bbl × millions of bbl.
3. **Refinery feed schedule** drifting from the optimal yield slate, eroding
   $/bbl margin by 0.3 – 0.7 % each month.

> **Target impact:** **$15 – $35 MM / year** for a 600-kbpd refining system,
> recovered through better batch sequencing, inventory rotation, and feed-slate
> alignment.

---

## 2. Data architecture

```
Sources → Bronze (PostgreSQL)             → Silver                     → Gold
─────────────────────────────────────────────────────────────────────────────
TMS pipeline noms (CSV/EDI)  → fact_pipeline_movement
Tank-gauge feeds (PI)        → fact_tank_inventory
Refinery PI tags             → fact_unit_throughput
SAP ERP work orders / costs  → dim_cost_center, fact_logistics_cost
Bills of lading              → fact_marine_shipment
                                                      ↓ pandas + sqlalchemy
                                            v_pipeline_utilization
                                            v_tank_turnover
                                            v_slate_alignment
                                                                    ↓ scipy / pulp
                                                          mv_optimization_plan
                                                          (LP solution + KPIs)
```

Optimization layer is a **mixed-integer linear program** solved with `pulp` or
`scipy.optimize.linprog`:

- Variables: barrels assigned per (origin terminal × pipeline × refinery × day).
- Constraints: pipeline capacity, refinery slate min/max, tank min/max, batch
  contiguity, transmix penalties.
- Objective: maximise refining gross margin – pipeline tariff – transmix loss.

---

## 3. PostgreSQL schema (DDL in `sql/01_schema.sql`)

| Table | Grain | Notes |
|---|---|---|
| `dim_terminal` | terminal | Houston, Corpus, Beaumont, ECHO, Cushing |
| `dim_pipeline` | segment | Seaway, Longhorn, Cactus, BridgeTex |
| `dim_refinery` | refinery | Baytown, Sweeny, Galveston Bay, Corpus West |
| `dim_crude_grade` | grade | WTI Mid, WCS, Mars, MEH, Bakken |
| `fact_pipeline_movement` | (pipe × day × batch) | RANGE partitioned by month |
| `fact_tank_inventory` | (tank × day) | linefill + tank-bottom carve-out |
| `fact_unit_throughput` | (refinery_unit × day) | feed bbl, yield % |
| `fact_marine_shipment` | (vessel × voyage) | demurrage detail |
| `fact_logistics_cost` | (cost_center × day) | tariff, transmix, demurrage |

All `fact_*` tables are partitioned by month and use BRIN on the time column.

---

## 4. Highlight SQL (sample in `sql/02_analytics_queries.sql`)

- **Pipeline utilisation & batch density** (window-based gap detection)
- **Tank turnover days = inventory / 7-day moving avg movement** (rolling join)
- **Slate alignment score** = SUM-product of refinery feed deviations from
  declared slate, computed via `LATERAL` joins
- **What-if margin uplift** under proposed batch order, expressed as
  `WITH RECURSIVE` chained CTE that propagates batch transmix forward

---

## 5. Python pipeline (`pipelines/`)

```
config.py          pydantic-settings
logger.py          structured logs
db.py              sqlalchemy + COPY
ingest.py          parse TMS CSVs, PI exports, ERP extracts
transform.py       allocate bbl to refinery feed; compute transmix
optimize.py        build pulp MILP, solve, write mv_optimization_plan
orchestrator.py    CLI: schema | seed | optimize
```

Optimisation is encapsulated in a `LogisticsLP` class with `.build()`,
`.solve()`, `.diagnostics()` — auditable, rerunnable, deterministic with seed.

---

## 6. Models / techniques

| Technique | Library | Purpose |
|---|---|---|
| MILP batch sequencing | `pulp` | minimise transmix + tariff cost |
| EOQ-style reorder policy | `numpy` | tank-bottom rotation triggers |
| Time-series anomaly detection | `prophet` / `statsmodels` | unusual nominations |
| Network flow visualisation | `networkx` + `plotly` | dashboard graph view |

---

## 7. KPIs

| KPI | Target |
|---|---|
| Pipeline utilisation % | > 92 % |
| Avg tank turnover (days) | ≤ 8 |
| Slate alignment score | > 0.90 (1.0 = perfect) |
| Transmix loss ($/bbl) | < $0.55 |
| Demurrage cost ($/voyage) | < $35k |

---

## 8. Executive summary

> A midstream + trading logistics analytics product that ingests TMS pipeline
> nominations, refinery PI throughput, and ERP cost data into a partitioned
> PostgreSQL schema; computes pipeline utilisation, tank turnover, and slate
> alignment KPIs in advanced SQL; and solves a daily MILP that re-sequences
> batches to **lift refining margin by ~$0.45/bbl on the touched volume**,
> equating to **$15 – $35 MM / year** for a 600-kbpd Gulf-Coast system.

---

## How to extend this blueprint into a runnable project

1. Apply `sql/01_schema.sql` to your existing Postgres (`docker compose up -d`).
2. Drop your TMS CSVs into `data/raw/` and run
   `python -m 02_supply_chain_logistics.pipelines.orchestrator ingest`.
3. Author the LP solver in `pipelines/optimize.py` (skeleton present).
4. Reuse the `01_production_optimization/dashboard/app.py` styling; swap the
   data layer to read `mv_optimization_plan`.
