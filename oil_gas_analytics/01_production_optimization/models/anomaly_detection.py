"""Underperformer detection via residuals + IsolationForest."""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

from .decline_curves import hyperbolic


def _features(df_well: pd.DataFrame, fit: dict) -> dict:
    """Engineer features from last 90 days for one well."""
    last = df_well.tail(90).copy()
    if last.empty or fit.get("model_form") != "hyperbolic":
        return {}
    t_yrs = (last["days_on"] / 365.0).to_numpy()
    yhat = hyperbolic(t_yrs, fit["qi_bopd"], fit["di_per_year"], fit["b_factor"])
    actual = last["boe"].to_numpy()
    eps = 1e-6
    residual = (actual - yhat) / np.maximum(yhat, eps)
    water = last["water_bbl"].to_numpy()
    oil = last["oil_bbl"].to_numpy()
    wc = water / np.maximum(water + oil, eps)
    return {
        "well_id":        int(df_well["well_id"].iloc[0]),
        "resid_mean":     float(np.nanmean(residual)),
        "resid_std":      float(np.nanstd(residual)),
        "wc_slope":       float(np.polyfit(np.arange(len(wc)), wc, 1)[0]) if len(wc) > 5 else 0.0,
        "downtime_pct":   float(last["downtime_hr"].mean() / 24.0),
        "decline_implied":float(fit.get("di_per_year", 0)),
    }


def score_underperformers(
    daily: pd.DataFrame,
    fits: pd.DataFrame,
    contamination: float = 0.08,
    threshold: float = 0.65,
) -> pd.DataFrame:
    """Return one row per well: iforest score + underperformer flag.

    daily : long-form (well_id, days_on, oil_bbl, gas_mcf, water_bbl, downtime_hr)
    fits  : one row per well (well_id, model_form, qi_bopd, di_per_year, b_factor)
    """
    fit_map = fits.set_index("well_id").to_dict(orient="index")
    daily = daily.copy()
    daily["boe"] = daily["oil_bbl"] + daily["gas_mcf"] / 6.0
    rows = []
    for wid, grp in daily.groupby("well_id"):
        fit = fit_map.get(wid)
        if not fit:
            continue
        feats = _features(grp.sort_values("days_on"), fit)
        if feats:
            rows.append(feats)
    if not rows:
        return pd.DataFrame(columns=["well_id", "iforest_score", "residual_z", "is_underperformer"])
    feat_df = pd.DataFrame(rows)
    X = feat_df[["resid_mean", "resid_std", "wc_slope", "downtime_pct", "decline_implied"]].fillna(0)
    iso = IsolationForest(contamination=contamination, random_state=42, n_estimators=200)
    iso.fit(X)
    raw = -iso.score_samples(X)               # higher = more anomalous
    raw_norm = (raw - raw.min()) / (raw.max() - raw.min() + 1e-9)
    feat_df["iforest_score"] = raw_norm
    feat_df["residual_z"] = (
        (feat_df["resid_mean"] - feat_df["resid_mean"].mean())
        / (feat_df["resid_mean"].std(ddof=0) + 1e-9)
    )
    feat_df["is_underperformer"] = (
        (feat_df["iforest_score"] > threshold) & (feat_df["resid_mean"] < -0.10)
    )
    return feat_df[["well_id", "iforest_score", "residual_z", "is_underperformer"]]
