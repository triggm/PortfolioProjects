"""KMeans well-tier segmentation."""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.preprocessing import StandardScaler

TIER_LABELS = ["Tier 1", "Tier 2", "Tier 3", "Tier 4"]


def segment_wells(features: pd.DataFrame, k: int = 4, seed: int = 42) -> pd.DataFrame:
    """Cluster wells by normalized productivity + decline behaviour.

    Tiers are *re-ordered* by descending median boe_per_ft so that
    Tier 1 = highest productivity, Tier 4 = lowest.
    """
    cols = ["boe_per_ft_30d", "decline_di", "water_cut", "gor"]
    X = features[cols].fillna(features[cols].median())
    Xs = StandardScaler().fit_transform(X)
    km = KMeans(n_clusters=k, n_init=20, random_state=seed)
    raw_labels = km.fit_predict(Xs)
    # Order by descending boe_per_ft median per cluster
    order = (
        pd.DataFrame({"raw": raw_labels, "boe": features["boe_per_ft_30d"]})
        .groupby("raw")["boe"].median().sort_values(ascending=False).index.tolist()
    )
    relabel = {raw: TIER_LABELS[i] for i, raw in enumerate(order)}
    out = features[["well_id", "boe_per_ft_30d"]].copy()
    out["tier_label"] = [relabel[lbl] for lbl in raw_labels]
    out = out.rename(columns={"boe_per_ft_30d": "boe_per_ft"})
    return out
