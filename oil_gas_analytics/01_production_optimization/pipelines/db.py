"""SQLAlchemy engine + COPY helper for fast bulk loads."""
from __future__ import annotations

import io
import time
from contextlib import contextmanager
from typing import Iterator

import pandas as pd
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import OperationalError

from .config import get_settings
from .logger import get_logger

log = get_logger(__name__)


def make_engine() -> Engine:
    """Engine with connection pooling and pre-ping."""
    return create_engine(
        get_settings().database_url,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=10,
        future=True,
    )


def wait_for_db(engine: Engine, retries: int = 30, delay: float = 1.0) -> None:
    """Block until the DB accepts connections, surfacing only the final error."""
    for attempt in range(1, retries + 1):
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return
        except OperationalError as exc:
            log.info("DB not ready (attempt %d/%d): %s", attempt, retries, exc.orig)
            time.sleep(delay)
    raise RuntimeError("Postgres did not become reachable in time")


@contextmanager
def transaction(engine: Engine) -> Iterator:
    """Commit on success, rollback on exception."""
    with engine.begin() as conn:
        yield conn


def copy_dataframe(
    engine: Engine,
    df: pd.DataFrame,
    table: str,
    schema: str = "ogx",
    columns: list[str] | None = None,
) -> int:
    """High-throughput bulk insert using PostgreSQL COPY ... FROM STDIN.

    Returns the number of rows written.
    """
    if df.empty:
        return 0
    cols = columns or list(df.columns)
    raw = engine.raw_connection()
    try:
        with raw.cursor() as cur:
            buf = io.StringIO()
            df.to_csv(buf, index=False, header=False, columns=cols, na_rep="\\N")
            buf.seek(0)
            cur.copy_expert(
                f'COPY {schema}."{table}" ({", ".join(cols)}) '
                f"FROM STDIN WITH (FORMAT CSV, NULL '\\N')",
                buf,
            )
        raw.commit()
    finally:
        raw.close()
    log.info("COPY %s.%s — %d rows", schema, table, len(df))
    return len(df)


def execute_sql_file(engine: Engine, path: str) -> None:
    """Execute a multi-statement .sql file."""
    with open(path, "r", encoding="utf-8") as fh:
        sql_text = fh.read()
    with engine.begin() as conn:
        conn.exec_driver_sql(sql_text)
    log.info("Applied SQL file: %s", path)
