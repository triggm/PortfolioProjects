"""Unit tests for decline curve fitting kernels."""
from __future__ import annotations

import numpy as np

from importlib import import_module
dc = import_module("01_production_optimization.models.decline_curves")


def test_exponential_recovers_parameters() -> None:
    rng = np.random.default_rng(0)
    qi_true, di_true = 800.0, 0.55
    t = np.arange(1, 365 * 2) / 365.0
    q = dc.exponential(t, qi_true, di_true) * np.exp(rng.normal(0, 0.01, len(t)))
    fits = dc.fit_decline_curve(t * 365, q)
    assert any(f.status == "ok" for f in fits)
    best = dc.select_best(fits)
    assert best.status == "ok"
    assert abs(best.qi - qi_true) / qi_true < 0.10
    assert best.r_squared > 0.95


def test_hyperbolic_eur_finite() -> None:
    t = np.arange(1, 1500) / 365.0
    q = dc.hyperbolic(t, qi=1000.0, di=0.7, b=1.1)
    fits = dc.fit_decline_curve(t * 365, q)
    best = dc.select_best(fits)
    assert best.status == "ok"
    assert np.isfinite(best.eur_bbl)
    assert best.eur_bbl > 0


def test_insufficient_data_status() -> None:
    fits = dc.fit_decline_curve(np.arange(20), np.ones(20))
    assert fits[0].status == "insufficient_data"
