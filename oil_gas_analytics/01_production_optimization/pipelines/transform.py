"""ETL helpers for bronze→silver. Most of the data is generated already
clean, so this layer focuses on calendar fill and downtime adjustment for
the analytics layer."""
from __future__ import annotations

import pandas as pd
from sqlalchemy.engine import Engine

from .logger import get_logger

log = get_logger(__name__)

PRODUCTION_QUERY = """
SELECT  p.well_id,
        p.prod_date,
        p.oil_bbl, p.gas_mcf, p.water_bbl, p.downtime_hr,
        (p.prod_date - w.first_prod_date)::int AS days_on
FROM    ogx.fact_daily_production p
JOIN    ogx.dim_well w USING (well_id)
WHERE   p.oil_bbl IS NOT NULL
ORDER  BY p.well_id, p.prod_date;
"""


def load_production(engine: Engine) -> pd.DataFrame:
    df = pd.read_sql(PRODUCTION_QUERY, engine)
    log.info("Loaded %d production rows for analytics", len(df))
    return df
