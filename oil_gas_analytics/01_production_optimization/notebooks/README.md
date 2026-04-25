# Notebooks

Three Jupyter notebooks anchor the analytics narrative — open them via
`make notebook`:

| Notebook                       | Purpose                                                     |
|--------------------------------|-------------------------------------------------------------|
| `01_eda.ipynb`                 | Exploratory data analysis on `fact_daily_production`        |
| `02_decline_curve_fitting.ipynb` | Fit Arps forms, compare AIC, plot type curves               |
| `03_business_insights.ipynb`   | Quantify uplift opportunity, build action list, plot tiers  |

Each notebook reads from PostgreSQL via the same SQLAlchemy engine used
by the pipelines, so the analyses are reproducible and idempotent.

> **Tip** — In the dashboard the same insights are surfaced for
> non-technical stakeholders. The notebooks are the engineering bench.
