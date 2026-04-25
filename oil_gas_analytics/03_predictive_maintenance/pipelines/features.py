"""Feature engineering skeleton for predictive maintenance.

Produces 60-minute window features per asset from `fact_sensor_minute`.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.signal import welch


def engineer_window(window: pd.DataFrame) -> dict:
    """Compute features over a 60-row (1-minute) DataFrame for one asset.

    Expects columns: ts, mean_val, std_val, measurement.
    """
    feats: dict = {"window_end": window["ts"].max()}
    vib = window.query("measurement == 'VIBRATION_X'")["mean_val"].to_numpy()
    if vib.size > 8:
        feats["rms_vibration"] = float(np.sqrt(np.mean(vib ** 2)))
        f, p = welch(vib, fs=1.0, nperseg=min(32, vib.size))
        feats["fft_band_5_15hz"] = float(p[(f >= 5) & (f < 15)].sum())
        feats["fft_band_15_50hz"] = float(p[(f >= 15) & (f < 50)].sum())
    bt = window.query("measurement == 'BEARING_TEMP'")["mean_val"].to_numpy()
    if bt.size > 0:
        feats["bearing_temp_delta"] = float(bt.max() - bt.min())
    pr = window.query("measurement == 'DISCHARGE_PRESSURE'")["mean_val"].to_numpy()
    if pr.size > 0:
        feats["pressure_var"] = float(pr.var())
    return feats
