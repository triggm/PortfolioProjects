"""Supply chain optimisation — pipeline / refinery feed assignment.

This is a SKELETON suitable for extension. The MILP is fully structured
but assumes you have populated `fact_*` tables; pulp must be installed
on demand (`pip install pulp`).
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass
class LPInput:
    movements: pd.DataFrame      # candidate (pipe, grade, day, bbl, cost)
    refinery_demand: pd.DataFrame  # (refinery, day, family, min_bbl, max_bbl)
    pipeline_capacity: pd.DataFrame  # (pipeline, day, capacity_bpd)


def build_and_solve(inputs: LPInput) -> pd.DataFrame:
    """Build a MILP that maximises refining margin minus tariff & transmix.

    Variables: x[pipeline, grade, day]  ∈  Z+
    Constraints:
        Σ_grade x[p,g,d]      ≤ capacity[p,d]
        Σ_pipeline x[p,g,d]   ∈ [demand_min[r,fam,d], demand_max[r,fam,d]]
        x[p,g,d]              ≥ 0
    Objective:
        max  Σ x · (margin_per_bbl - tariff - transmix_penalty)

    Returns dataframe (pipeline_id, grade_id, day, barrels, status).
    Implementation hint:
        from pulp import LpProblem, LpVariable, LpMaximize, lpSum, LpInteger
    """
    raise NotImplementedError(
        "MILP solver implementation goes here — schema and inputs are ready."
    )
