"""End-to-end orchestrator. Subcommands: schema | seed | analyze | all."""
from __future__ import annotations

import argparse
import sys
import uuid
from pathlib import Path

import numpy as np
import pandas as pd

from ..data.generate_synthetic import run_seed
from ..models.anomaly_detection import score_underperformers
from ..models.decline_curves import fit_decline_curve, select_best
from ..models.well_segmentation import segment_wells
from .db import execute_sql_file, make_engine, transaction, wait_for_db, copy_dataframe
from .logger import get_logger
from .transform import load_production

log = get_logger(__name__)

SQL_DIR = Path(__file__).resolve().parents[1] / "sql"


def cmd_schema() -> None:
    eng = make_engine()
    wait_for_db(eng)
    execute_sql_file(eng, str(SQL_DIR / "01_schema.sql"))
    execute_sql_file(eng, str(SQL_DIR / "02_views.sql"))
    log.info("Schema + views applied")


def cmd_seed() -> None:
    run_seed()


def cmd_analyze() -> None:
    eng = make_engine()
    wait_for_db(eng)
    log.info("=== ANALYZE: decline curves ===")
    daily = load_production(eng)
    if daily.empty:
        log.error("No production rows. Run `make seed` first.")
        sys.exit(1)

    fit_run_id = str(uuid.uuid4())
    fit_rows: list[dict] = []
    selected_rows: list[dict] = []
    for wid, grp in daily.groupby("well_id"):
        grp = grp.sort_values("days_on")
        boe = grp["oil_bbl"].to_numpy() + grp["gas_mcf"].to_numpy() / 6.0
        fits = fit_decline_curve(grp["days_on"].to_numpy(), boe)
        for f in fits:
            fit_rows.append({
                "fit_run_id": fit_run_id, "well_id": int(wid),
                "model_form": f.model_form, "qi_bopd": round(f.qi, 2),
                "di_per_year": round(f.di, 4), "b_factor": round(f.b, 3),
                "r_squared": round(f.r_squared, 4),
                "aic": None if np.isinf(f.aic) else round(f.aic, 2),
                "eur_bbl": round(f.eur_bbl, 1),
                "fit_window_days": f.n_obs,
                "fit_status": f.status,
                "fit_message": f.message,
            })
        best = select_best(fits)
        if best.status == "ok":
            selected_rows.append({
                "well_id": int(wid),
                "model_form": best.model_form,
                "qi_bopd": best.qi, "di_per_year": best.di, "b_factor": best.b,
                "r_squared": best.r_squared, "eur_bbl": best.eur_bbl,
            })
    fits_df = pd.DataFrame(fit_rows)
    with transaction(eng) as conn:
        conn.exec_driver_sql("TRUNCATE ogx.fact_decline_fit RESTART IDENTITY")
    copy_dataframe(eng, fits_df, "fact_decline_fit", columns=list(fits_df.columns))
    log.info("Wrote %d decline fits (%d wells)", len(fits_df), len(selected_rows))

    log.info("=== ANALYZE: anomaly detection ===")
    sel_df = pd.DataFrame(selected_rows)
    scores = score_underperformers(daily, sel_df)
    score_run_id = str(uuid.uuid4())
    last_dates = daily.groupby("well_id")["prod_date"].max().reset_index()
    scores = scores.merge(last_dates, on="well_id", how="left").rename(
        columns={"prod_date": "score_date"}
    )
    scores["score_run_id"] = score_run_id
    scores = scores[["score_run_id", "well_id", "score_date",
                     "iforest_score", "residual_z", "is_underperformer"]]
    with transaction(eng) as conn:
        conn.exec_driver_sql("TRUNCATE ogx.fact_anomaly_score RESTART IDENTITY")
    copy_dataframe(eng, scores, "fact_anomaly_score", columns=list(scores.columns))
    log.info("Scored %d wells, %d underperformers",
             len(scores), int(scores["is_underperformer"].sum()))

    log.info("=== ANALYZE: well-tier segmentation ===")
    last30 = (daily.sort_values("prod_date")
              .groupby("well_id").tail(30)
              .groupby("well_id").agg(
                  boe_30d=("oil_bbl", lambda s: float(s.sum() + 0)),
                  oil_30d=("oil_bbl", "sum"),
                  gas_30d=("gas_mcf", "sum"),
                  water_30d=("water_bbl", "sum"),
              ).reset_index())
    last30["boe_30d"] = last30["oil_30d"] + last30["gas_30d"] / 6.0
    laterals = pd.read_sql(
        "SELECT well_id, lateral_length_ft FROM ogx.dim_well", eng
    )
    feats = (last30.merge(laterals, on="well_id")
                   .merge(sel_df[["well_id", "di_per_year"]], on="well_id"))
    feats["boe_per_ft_30d"] = feats["boe_30d"] / feats["lateral_length_ft"] / 30.0
    feats["decline_di"] = feats["di_per_year"]
    feats["water_cut"] = feats["water_30d"] / (feats["water_30d"] + feats["oil_30d"]).clip(lower=1e-3)
    feats["gor"] = feats["gas_30d"] / feats["oil_30d"].clip(lower=1e-3) * 1000.0
    tiers = segment_wells(feats[["well_id", "boe_per_ft_30d", "decline_di", "water_cut", "gor"]])
    cohort_run_id = str(uuid.uuid4())
    tiers["cohort_run_id"] = cohort_run_id
    tiers = tiers[["cohort_run_id", "well_id", "tier_label", "boe_per_ft"]]
    with transaction(eng) as conn:
        conn.exec_driver_sql("TRUNCATE ogx.dim_well_tier RESTART IDENTITY")
    copy_dataframe(eng, tiers, "dim_well_tier", columns=list(tiers.columns))
    with transaction(eng) as conn:
        conn.exec_driver_sql("REFRESH MATERIALIZED VIEW ogx.mv_exec_kpis")
    log.info("Tiering complete. Refreshed mv_exec_kpis.")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["schema", "seed", "analyze", "all"])
    args = parser.parse_args(argv)
    if args.command in ("schema", "all"):
        cmd_schema()
    if args.command in ("seed", "all"):
        cmd_seed()
    if args.command in ("analyze", "all"):
        cmd_analyze()


if __name__ == "__main__":
    main()
