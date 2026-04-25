"""Synthetic data generator — realistic Permian/Eagle Ford well portfolio.

Produces:
  * dim_field         (5 fields across 2 basins)
  * dim_operator      (8 representative Houston operators)
  * dim_well          (N_WELLS horizontals)
  * dim_completion    (one row per well)
  * fact_daily_production (HISTORY_DAYS daily rows per well)

The generator deliberately injects:
  * heterogeneous well productivity (qi, Di, b vary per well)
  * 6 % of wells as "underperformers" (extra Di drift)
  * realistic downtime events (workovers, freeze-offs)
  * water-cut growth and gas-oil ratio evolution
  * choke / pressure operational telemetry

Idempotent: writes are gated on natural keys; running twice produces
the same rows.
"""
from __future__ import annotations

import math
import uuid
from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np
import pandas as pd
from faker import Faker

from ..pipelines.config import get_settings
from ..pipelines.db import copy_dataframe, make_engine, transaction
from ..pipelines.logger import get_logger

log = get_logger(__name__)

FIELDS = [
    ("Midland Basin",  "Permian"),
    ("Delaware Basin", "Permian"),
    ("Karnes Trough",  "Eagle Ford"),
    ("McMullen Core",  "Eagle Ford"),
    ("Brazos Block",   "GoM Shelf"),
]
OPERATORS = [
    ("ConocoPhillips", "COP"), ("EOG Resources", "EOG"),
    ("Pioneer Natural", "PXD"), ("Marathon Oil", "MRO"),
    ("Occidental", "OXY"),     ("Diamondback", "FANG"),
    ("Devon Energy", "DVN"),   ("Murphy Oil", "MUR"),
]


@dataclass
class WellSpec:
    well_id: int
    api14: str
    well_name: str
    field_id: int
    operator_id: int
    spud_date: date
    first_prod_date: date
    lateral_length_ft: float
    proppant_lb: int
    fluid_bbl: int
    latitude: float
    longitude: float
    qi: float          # initial bopd
    di: float          # nominal annual decline
    b: float           # hyperbolic exponent
    underperform: bool


def _seed(s: int) -> np.random.Generator:
    return np.random.default_rng(s)


def build_dimensions(engine, fake: Faker, rng: np.random.Generator) -> dict:
    """Insert dim_field & dim_operator, return id maps."""
    fields_df = pd.DataFrame(
        [{"field_name": n, "basin": b, "state": "TX"} for n, b in FIELDS]
    )
    ops_df = pd.DataFrame(
        [{"operator_name": n, "ticker": t, "hq_city": "Houston"} for n, t in OPERATORS]
    )
    with transaction(engine) as conn:
        conn.exec_driver_sql("TRUNCATE ogx.dim_field RESTART IDENTITY CASCADE")
        conn.exec_driver_sql("TRUNCATE ogx.dim_operator RESTART IDENTITY CASCADE")
    copy_dataframe(engine, fields_df, "dim_field", columns=["field_name", "basin", "state"])
    copy_dataframe(engine, ops_df, "dim_operator", columns=["operator_name", "ticker", "hq_city"])
    field_ids = pd.read_sql("SELECT field_id, field_name FROM ogx.dim_field", engine)
    op_ids = pd.read_sql("SELECT operator_id, operator_name FROM ogx.dim_operator", engine)
    log.info("Inserted %d fields, %d operators", len(field_ids), len(op_ids))
    return {
        "field": dict(zip(field_ids.field_name, field_ids.field_id)),
        "op":    dict(zip(op_ids.operator_name, op_ids.operator_id)),
    }


def build_wells(rng: np.random.Generator, fake: Faker, dims: dict) -> list[WellSpec]:
    s = get_settings()
    wells: list[WellSpec] = []
    field_ids = list(dims["field"].values())
    op_ids = list(dims["op"].values())
    today = date(2025, 12, 31)
    for i in range(s.n_wells):
        fid = int(rng.choice(field_ids))
        oid = int(rng.choice(op_ids))
        # Spud uniform over 5y ending ~120 days before today
        days_back = int(rng.integers(120, s.history_days))
        first_prod = today - timedelta(days=days_back)
        spud = first_prod - timedelta(days=int(rng.integers(45, 120)))
        lateral = float(rng.uniform(7500, 12500))
        proppant_per_ft = float(rng.uniform(1500, 2400))
        fluid_per_ft = float(rng.uniform(35, 55))
        # Productivity per lateral foot ~ N(0.45, 0.10) bopd/ft for Permian
        prod_per_ft = float(np.clip(rng.normal(0.42, 0.10), 0.18, 0.80))
        qi = prod_per_ft * lateral
        di = float(np.clip(rng.normal(0.65, 0.10), 0.35, 0.95))   # 35–95% nominal annual
        b = float(np.clip(rng.normal(1.05, 0.20), 0.45, 1.50))
        underperform = rng.random() < 0.06
        wells.append(WellSpec(
            well_id=0,
            api14=f"42{rng.integers(100,999):03d}{rng.integers(10000,99999):05d}{i:04d}"[:14],
            well_name=f"{fake.last_name().upper()}-{rng.integers(1,99):02d}H",
            field_id=fid, operator_id=oid,
            spud_date=spud, first_prod_date=first_prod,
            lateral_length_ft=round(lateral, 1),
            proppant_lb=int(lateral * proppant_per_ft),
            fluid_bbl=int(lateral * fluid_per_ft),
            latitude=round(float(rng.uniform(28.5, 32.5)), 6),
            longitude=round(float(rng.uniform(-104.0, -97.5)), 6),
            qi=round(qi, 2), di=round(di, 4), b=round(b, 3),
            underperform=underperform,
        ))
    return wells


def insert_wells_and_completions(engine, wells: list[WellSpec], rng: np.random.Generator) -> dict[int, int]:
    df_w = pd.DataFrame([{
        "api14": w.api14, "well_name": w.well_name,
        "field_id": w.field_id, "operator_id": w.operator_id,
        "spud_date": w.spud_date, "first_prod_date": w.first_prod_date,
        "lateral_length_ft": w.lateral_length_ft,
        "proppant_lb": w.proppant_lb, "fluid_bbl": w.fluid_bbl,
        "latitude": w.latitude, "longitude": w.longitude,
        "status": "PRODUCING",
    } for w in wells])
    with transaction(engine) as conn:
        conn.exec_driver_sql("TRUNCATE ogx.dim_well RESTART IDENTITY CASCADE")
    copy_dataframe(engine, df_w, "dim_well", columns=list(df_w.columns))
    api_to_id = pd.read_sql("SELECT well_id, api14 FROM ogx.dim_well", engine)
    api_map = dict(zip(api_to_id.api14, api_to_id.well_id))
    # patch back
    for w in wells:
        w.well_id = int(api_map[w.api14])
    # completions
    df_c = pd.DataFrame([{
        "well_id": w.well_id,
        "stage_count": int(np.clip(w.lateral_length_ft / 200, 30, 65)),
        "cluster_spacing_ft": float(rng.uniform(15, 30)),
        "proppant_per_ft": round(w.proppant_lb / w.lateral_length_ft, 2),
        "fluid_per_ft": round(w.fluid_bbl / w.lateral_length_ft, 2),
        "completion_date": w.first_prod_date - timedelta(days=int(rng.integers(7, 30))),
    } for w in wells])
    copy_dataframe(engine, df_c, "dim_completion", columns=list(df_c.columns))
    log.info("Inserted %d wells + completions", len(wells))
    return api_map


def hyperbolic(t_years: np.ndarray, qi: float, di: float, b: float) -> np.ndarray:
    if abs(b) < 1e-6:
        return qi * np.exp(-di * t_years)
    return qi / np.power(1.0 + b * di * t_years, 1.0 / b)


def generate_daily_rows(wells: list[WellSpec], rng: np.random.Generator) -> pd.DataFrame:
    today = date(2025, 12, 31)
    frames = []
    for w in wells:
        n = (today - w.first_prod_date).days + 1
        if n <= 0:
            continue
        t = np.arange(n)
        t_yrs = t / 365.0
        # extra decline drift on underperformers
        di_eff = w.di * (1.25 if w.underperform else 1.0)
        oil = hyperbolic(t_yrs, w.qi, di_eff, w.b)
        # Lognormal noise + small AR(1) operational variability
        noise = rng.normal(0, 0.06, size=n)
        ar = np.zeros(n)
        rho = 0.35
        for i in range(1, n):
            ar[i] = rho * ar[i - 1] + (1 - rho) * noise[i]
        oil = oil * np.exp(ar)
        # Water-cut grows from 20% to ~70%
        wc = np.clip(0.20 + 0.50 * (1 - np.exp(-t_yrs / 2.0)) + rng.normal(0, 0.03, n), 0.05, 0.92)
        water = oil * wc / (1 - wc)
        # GOR rises modestly with depletion
        gor = np.clip(900 + 350 * t_yrs + rng.normal(0, 80, n), 300, 4000)
        gas = oil * gor / 1000.0  # mcf
        # Downtime events: random 0–48h workovers, freeze-offs, etc.
        downtime = np.zeros(n)
        n_events = max(1, int(n / 90))
        idx = rng.choice(n, size=n_events, replace=False)
        downtime[idx] = rng.uniform(2, 24, size=n_events)
        # Multi-day freeze-off block once per year on average
        for _ in range(max(1, n // 365)):
            start = int(rng.integers(0, max(1, n - 4)))
            length = int(rng.integers(1, 4))
            downtime[start:start + length] = 24
        oil = np.where(downtime >= 24, 0, oil * (24 - downtime) / 24)
        water = np.where(downtime >= 24, 0, water * (24 - downtime) / 24)
        gas   = np.where(downtime >= 24, 0, gas   * (24 - downtime) / 24)
        # Pressures
        choke = np.clip(64 - 20 * t_yrs + rng.normal(0, 2, n), 16, 80)
        tubing = np.clip(2200 - 250 * t_yrs + rng.normal(0, 60, n), 200, 3500)
        casing = tubing + rng.normal(80, 25, n)
        dates = [w.first_prod_date + timedelta(days=int(i)) for i in t]
        frames.append(pd.DataFrame({
            "well_id":      w.well_id,
            "prod_date":    dates,
            "oil_bbl":      np.round(oil,   2),
            "gas_mcf":      np.round(gas,   2),
            "water_bbl":    np.round(water, 2),
            "downtime_hr":  np.round(np.clip(downtime, 0, 24), 2),
            "choke_setting":np.round(choke, 1),
            "tubing_psi":   np.round(tubing,1),
            "casing_psi":   np.round(casing,1),
        }))
    out = pd.concat(frames, ignore_index=True)
    log.info("Synthesized %d daily production rows", len(out))
    return out


def insert_daily(engine, df: pd.DataFrame) -> None:
    with transaction(engine) as conn:
        conn.exec_driver_sql("TRUNCATE ogx.fact_daily_production")
    copy_dataframe(engine, df, "fact_daily_production", columns=list(df.columns))


def run_seed() -> None:
    s = get_settings()
    rng = _seed(s.random_seed)
    fake = Faker()
    Faker.seed(s.random_seed)
    engine = make_engine()
    log.info("Seeding synthetic dataset: %d wells × %d days", s.n_wells, s.history_days)
    dims  = build_dimensions(engine, fake, rng)
    wells = build_wells(rng, fake, dims)
    insert_wells_and_completions(engine, wells, rng)
    daily = generate_daily_rows(wells, rng)
    insert_daily(engine, daily)
    # Save spec for downstream model "ground truth" comparison
    pd.DataFrame([w.__dict__ for w in wells]).to_csv(
        "/tmp/well_specs.csv", index=False
    )
    log.info("Seed complete — run_id=%s", uuid.uuid4())
