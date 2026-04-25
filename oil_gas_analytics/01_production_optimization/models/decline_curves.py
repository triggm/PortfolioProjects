"""Arps decline curve fitting at production-engineering quality.

Forms supported:
    exponential: q(t) = qi * exp(-Di * t)
    harmonic   : q(t) = qi / (1 + Di * t)
    hyperbolic : q(t) = qi / (1 + b * Di * t) ** (1/b),  0 < b < 1.5

Selection criterion: lower AIC wins (penalises extra parameters of hyperbolic).
EUR is integrated analytically to a 30-year economic limit.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np
from scipy.optimize import curve_fit

ECON_LIMIT_YEARS = 30.0
ModelForm = Literal["exponential", "harmonic", "hyperbolic"]


def exponential(t: np.ndarray, qi: float, di: float) -> np.ndarray:
    return qi * np.exp(-di * t)


def harmonic(t: np.ndarray, qi: float, di: float) -> np.ndarray:
    return qi / (1.0 + di * t)


def hyperbolic(t: np.ndarray, qi: float, di: float, b: float) -> np.ndarray:
    b = max(b, 1e-3)
    return qi / np.power(1.0 + b * di * t, 1.0 / b)


@dataclass(frozen=True)
class FitResult:
    model_form: ModelForm
    qi: float
    di: float
    b: float
    r_squared: float
    aic: float
    eur_bbl: float
    n_obs: int
    status: str = "ok"
    message: str | None = None


def _r2(y: np.ndarray, yhat: np.ndarray) -> float:
    ss_res = float(np.sum((y - yhat) ** 2))
    ss_tot = float(np.sum((y - y.mean()) ** 2))
    return 1.0 - ss_res / ss_tot if ss_tot > 0 else 0.0


def _aic(y: np.ndarray, yhat: np.ndarray, k: int) -> float:
    n = len(y)
    rss = float(np.sum((y - yhat) ** 2))
    if rss <= 0 or n <= k + 1:
        return float("inf")
    return float(n * np.log(rss / n) + 2 * k)


def _eur(form: ModelForm, qi: float, di: float, b: float) -> float:
    """EUR in barrels, integrating q(t) (bopd) over [0, 30y] with t in years."""
    days_per_year = 365.0
    t_end = ECON_LIMIT_YEARS
    if form == "exponential":
        # ∫qi*exp(-Di t) dt = qi/Di (1 - exp(-Di T))
        eur_year = qi / di * (1 - np.exp(-di * t_end))
    elif form == "harmonic":
        # ∫qi/(1+Di t) dt = qi/Di * ln(1+Di T)
        eur_year = qi / di * np.log(1 + di * t_end)
    else:  # hyperbolic
        if abs(b - 1.0) < 1e-3:
            eur_year = qi / di * np.log(1 + di * t_end)
        else:
            eur_year = (qi / ((1 - b) * di)) * (1 - (1 + b * di * t_end) ** (1 - 1 / b))
    # qi is per-day; integrating over years scales by 365
    return float(eur_year * days_per_year)


def _fit_one(form: ModelForm, t: np.ndarray, q: np.ndarray) -> FitResult | None:
    try:
        if form == "exponential":
            p0 = [q[0], 0.5]
            bounds = ([0, 1e-4], [q.max() * 5, 5.0])
            popt, _ = curve_fit(exponential, t, q, p0=p0, bounds=bounds, maxfev=5000)
            yhat = exponential(t, *popt)
            k = 2
            qi, di, b = popt[0], popt[1], 0.0
        elif form == "harmonic":
            p0 = [q[0], 0.5]
            bounds = ([0, 1e-4], [q.max() * 5, 5.0])
            popt, _ = curve_fit(harmonic, t, q, p0=p0, bounds=bounds, maxfev=5000)
            yhat = harmonic(t, *popt)
            k = 2
            qi, di, b = popt[0], popt[1], 1.0
        else:
            p0 = [q[0], 0.7, 1.0]
            bounds = ([0, 1e-4, 0.05], [q.max() * 5, 5.0, 2.0])
            popt, _ = curve_fit(hyperbolic, t, q, p0=p0, bounds=bounds, maxfev=8000)
            yhat = hyperbolic(t, *popt)
            k = 3
            qi, di, b = popt
        return FitResult(
            model_form=form,
            qi=float(qi), di=float(di), b=float(b),
            r_squared=_r2(q, yhat),
            aic=_aic(q, yhat, k),
            eur_bbl=_eur(form, float(qi), float(di), float(b)),
            n_obs=len(q),
        )
    except Exception as exc:
        return FitResult(
            model_form=form, qi=0, di=0, b=0,
            r_squared=0, aic=float("inf"), eur_bbl=0,
            n_obs=len(q), status="failed", message=str(exc),
        )


def fit_decline_curve(
    days_on: np.ndarray,
    daily_rate_bopd: np.ndarray,
    min_obs: int = 60,
) -> list[FitResult]:
    """Fit all three Arps forms; return list (caller picks lowest AIC)."""
    mask = (~np.isnan(daily_rate_bopd)) & (daily_rate_bopd > 0)
    t = days_on[mask] / 365.0
    q = daily_rate_bopd[mask]
    if len(q) < min_obs:
        return [FitResult(
            model_form="hyperbolic", qi=0, di=0, b=0,
            r_squared=0, aic=float("inf"), eur_bbl=0, n_obs=len(q),
            status="insufficient_data",
            message=f"need {min_obs} obs, got {len(q)}",
        )]
    return [r for r in (
        _fit_one("exponential", t, q),
        _fit_one("harmonic",    t, q),
        _fit_one("hyperbolic",  t, q),
    ) if r is not None]


def select_best(fits: list[FitResult]) -> FitResult:
    ok = [f for f in fits if f.status == "ok"]
    if not ok:
        return fits[0]
    return min(ok, key=lambda f: f.aic)
