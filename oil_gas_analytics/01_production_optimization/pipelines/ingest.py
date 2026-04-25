"""Light bronze ingestion helper — placeholder for real source connectors.
The synthetic generator writes directly to silver, so this module is a
stub for the architecture diagram (CSV/Parquet → bronze.fact_*).
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd
from sqlalchemy.engine import Engine

from .db import copy_dataframe
from .logger import get_logger

log = get_logger(__name__)


def ingest_csv_to_bronze(engine: Engine, path: str | Path, table: str) -> int:
    df = pd.read_csv(path)
    log.info("Loaded %s — %d rows", path, len(df))
    return copy_dataframe(engine, df, table)
