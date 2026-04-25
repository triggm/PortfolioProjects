"""Volatility model skeleton — GARCH(1,1) via the `arch` library."""
from __future__ import annotations

import numpy as np
import pandas as pd


def fit_garch(log_returns: pd.Series, p: int = 1, q: int = 1) -> dict:
    """Fit GARCH(p,q) and return 1-day ahead conditional sigma.

    Caller should `pip install arch` — kept out of requirements to keep
    the flagship project lightweight.
    """
    from arch import arch_model  # local import; optional dep
    am = arch_model(log_returns * 100, vol="GARCH", p=p, q=q, mean="Zero", dist="t")
    res = am.fit(disp="off")
    fc = res.forecast(horizon=1, reindex=False)
    sigma_pct = float(np.sqrt(fc.variance.values[-1, 0]))
    return {
        "sigma_daily": sigma_pct / 100.0,
        "params": dict(res.params),
        "loglik": float(res.loglikelihood),
        "aic": float(res.aic),
    }
