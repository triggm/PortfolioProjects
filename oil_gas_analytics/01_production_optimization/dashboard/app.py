"""Executive dashboard — Production Optimization & Decline Curve Analysis.

Run:  make dashboard      (or)   streamlit run dashboard/app.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

# Allow importing the project package when launched via `streamlit run`.
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from importlib import import_module  # noqa: E402

cfg = import_module("01_production_optimization.pipelines.config")
db_mod = import_module("01_production_optimization.pipelines.db")

st.set_page_config(
    page_title="Houston Upstream — Production Optimization",
    page_icon=":oil_drum:",
    layout="wide",
)

# ---- Styling ---------------------------------------------------------
st.markdown(
    """
    <style>
      .block-container {padding-top: 1.5rem; max-width: 1500px;}
      .kpi {background:#0E1117; border:1px solid #2a2f3a; border-radius:14px;
            padding:18px 20px; margin-bottom:8px;}
      .kpi h4 {color:#9aa0a6; font-size:0.85rem; margin:0 0 4px 0;
               letter-spacing:0.04em; text-transform:uppercase;}
      .kpi .v {color:#F5C518; font-size:1.9rem; font-weight:700;
               font-variant-numeric:tabular-nums;}
      .kpi .sub {color:#8a8f9c; font-size:0.8rem;}
      .stApp {background:#0B0E14;}
    </style>
    """,
    unsafe_allow_html=True,
)


# ---- Data loaders ---------------------------------------------------
@st.cache_resource
def engine():
    return db_mod.make_engine()


@st.cache_data(ttl=300)
def load_kpis() -> dict:
    df = pd.read_sql("SELECT * FROM ogx.mv_exec_kpis", engine())
    return df.iloc[0].to_dict() if not df.empty else {}


@st.cache_data(ttl=300)
def load_action_list() -> pd.DataFrame:
    return pd.read_sql("SELECT * FROM ogx.v_action_list ORDER BY iforest_score DESC", engine())


@st.cache_data(ttl=300)
def load_field_monthly() -> pd.DataFrame:
    q = """
    SELECT  f.basin, f.field_name,
            date_trunc('month', p.prod_date)::date AS month,
            SUM(p.oil_bbl)              AS oil_bbl,
            SUM(p.gas_mcf)              AS gas_mcf,
            SUM(p.oil_bbl + p.gas_mcf/6.0) AS boe
    FROM    ogx.fact_daily_production p
    JOIN    ogx.dim_well  w ON w.well_id  = p.well_id
    JOIN    ogx.dim_field f ON f.field_id = w.field_id
    GROUP BY f.basin, f.field_name, date_trunc('month', p.prod_date);
    """
    return pd.read_sql(q, engine())


@st.cache_data(ttl=300)
def load_tiers() -> pd.DataFrame:
    q = """
    SELECT t.tier_label, COUNT(*) AS n_wells, AVG(t.boe_per_ft) AS avg_boe_per_ft
    FROM   ogx.dim_well_tier t
    GROUP  BY t.tier_label ORDER BY t.tier_label;
    """
    return pd.read_sql(q, engine())


@st.cache_data(ttl=300)
def load_well_list() -> pd.DataFrame:
    q = """
    SELECT  w.well_id, w.well_name, w.api14, f.field_name, op.operator_name,
            w.lateral_length_ft, w.first_prod_date,
            t.tier_label,
            lf.qi_bopd, lf.di_per_year, lf.b_factor, lf.eur_bbl, lf.r_squared, lf.model_form
    FROM    ogx.dim_well w
    JOIN    ogx.dim_field    f  ON f.field_id   = w.field_id
    JOIN    ogx.dim_operator op ON op.operator_id = w.operator_id
    LEFT JOIN ogx.dim_well_tier  t  ON t.well_id  = w.well_id
    LEFT JOIN ogx.v_latest_decline_fit lf ON lf.well_id = w.well_id
    ORDER BY w.well_name;
    """
    return pd.read_sql(q, engine())


@st.cache_data(ttl=300)
def load_well_history(well_id: int) -> pd.DataFrame:
    q = """
    SELECT  prod_date,
            oil_bbl, gas_mcf, water_bbl, downtime_hr,
            (prod_date - (SELECT first_prod_date FROM ogx.dim_well WHERE well_id=%(wid)s))::int AS days_on
    FROM    ogx.fact_daily_production
    WHERE   well_id = %(wid)s
    ORDER BY prod_date;
    """
    return pd.read_sql(q, engine(), params={"wid": int(well_id)})


# ---- HEADER ---------------------------------------------------------
st.markdown(
    "<h1 style='color:#F5C518;font-weight:800;letter-spacing:-0.02em;'>"
    "Houston Upstream &mdash; Production Optimization</h1>"
    "<p style='color:#9aa0a6;margin-top:-12px;'>"
    "Permian / Eagle Ford / GoM &middot; decline curves &middot; "
    "anomaly triage &middot; tier segmentation</p>",
    unsafe_allow_html=True,
)

try:
    kpis = load_kpis()
except Exception as exc:
    st.error(
        "Unable to read from PostgreSQL. Did you run "
        "`docker compose up -d`, `make seed`, then `make analyze`?\n\n"
        f"Underlying error: {exc}"
    )
    st.stop()

# ---- KPI ROW --------------------------------------------------------
ACTIVE = int(kpis.get("active_wells", 0))
BOE = float(kpis.get("field_boe_per_day", 0))
EUR = float(kpis.get("portfolio_eur_bbl", 0))
ULIST = int(kpis.get("underperformer_count", 0))
PRICE = 70.0  # $/bbl assumption
ACTION_DF = load_action_list()
UPLIFT = 0.0
if not ACTION_DF.empty and "boe_30d" in ACTION_DF.columns:
    avg_gap_bbl = ACTION_DF["boe_30d"].fillna(0).mean() * 0.18  # assume 18% recoverable
    UPLIFT = avg_gap_bbl * len(ACTION_DF) * 365 * PRICE

c1, c2, c3, c4, c5 = st.columns(5)
for col, (label, val, sub) in zip(
    [c1, c2, c3, c4, c5],
    [
        ("Active Wells",         f"{ACTIVE:,}",                "producing"),
        ("Field BOE / day",      f"{BOE:,.0f}",                "30-day downtime-adj"),
        ("Portfolio EUR (bbl)",  f"{EUR/1e6:,.2f} MMbbl",      "P50, hyperbolic"),
        ("Action List",          f"{ULIST}",                   "underperformers"),
        ("Uplift Opportunity",   f"${UPLIFT/1e6:,.1f} MM/yr",  f"@ ${PRICE:.0f}/bbl"),
    ],
):
    col.markdown(
        f"<div class='kpi'><h4>{label}</h4><div class='v'>{val}</div>"
        f"<div class='sub'>{sub}</div></div>",
        unsafe_allow_html=True,
    )

# ---- TABS -----------------------------------------------------------
tab1, tab2, tab3, tab4 = st.tabs(
    ["Field Performance", "Well Drilldown", "Tier Segmentation", "Action List"]
)

# ----- TAB 1 -------- FIELD PERFORMANCE -----------------------------
with tab1:
    fm = load_field_monthly()
    if fm.empty:
        st.info("No production data yet.")
    else:
        fig = px.area(
            fm.sort_values("month"),
            x="month", y="boe", color="field_name",
            labels={"boe": "Monthly BOE", "month": ""},
            color_discrete_sequence=px.colors.qualitative.Vivid,
        )
        fig.update_layout(
            template="plotly_dark", height=420,
            paper_bgcolor="#0B0E14", plot_bgcolor="#0B0E14",
            legend_title="", margin=dict(l=10, r=10, t=30, b=10),
        )
        st.plotly_chart(fig, use_container_width=True)
        # Basin oil vs gas
        basin_agg = fm.groupby("basin")[["oil_bbl", "gas_mcf"]].sum().reset_index()
        basin_agg["boe"] = basin_agg.oil_bbl + basin_agg.gas_mcf / 6.0
        fig2 = px.bar(
            basin_agg, x="basin", y="boe", color="basin",
            labels={"boe": "Lifetime BOE"},
            color_discrete_sequence=px.colors.qualitative.Set2,
        )
        fig2.update_layout(template="plotly_dark", height=320,
                           paper_bgcolor="#0B0E14", plot_bgcolor="#0B0E14",
                           showlegend=False)
        st.plotly_chart(fig2, use_container_width=True)

# ----- TAB 2 -------- WELL DRILLDOWN --------------------------------
with tab2:
    wells = load_well_list()
    if wells.empty:
        st.info("No wells found.")
    else:
        sel = st.selectbox(
            "Select a well",
            wells["well_id"],
            format_func=lambda i: f"{wells.set_index('well_id').loc[i,'well_name']}"
                                  f"  —  {wells.set_index('well_id').loc[i,'field_name']}"
                                  f"  ({wells.set_index('well_id').loc[i,'tier_label'] or '—'})",
        )
        meta = wells.set_index("well_id").loc[sel]
        cA, cB, cC, cD = st.columns(4)
        cA.metric("Lateral length (ft)", f"{meta.lateral_length_ft:,.0f}")
        cB.metric("First production",    str(meta.first_prod_date))
        cC.metric("Tier",                 str(meta.tier_label or "—"))
        cD.metric("EUR (bbl)",            f"{(meta.eur_bbl or 0):,.0f}")
        hist = load_well_history(int(sel))
        if not hist.empty and pd.notna(meta.qi_bopd):
            t_yrs = hist["days_on"].to_numpy() / 365.0
            qi, di, b = float(meta.qi_bopd), float(meta.di_per_year), float(meta.b_factor or 1.0)
            forecast = qi / (1 + b * di * t_yrs) ** (1 / max(b, 1e-3))
            actual = hist["oil_bbl"] + hist["gas_mcf"] / 6.0
            fig = go.Figure()
            fig.add_trace(go.Scatter(x=hist["prod_date"], y=actual,
                                     name="Actual BOE/day",
                                     mode="lines",
                                     line=dict(color="#F5C518", width=1.5)))
            fig.add_trace(go.Scatter(x=hist["prod_date"], y=forecast,
                                     name=f"Arps {meta.model_form}",
                                     mode="lines",
                                     line=dict(color="#5CC8FF", width=2, dash="dash")))
            fig.update_layout(
                template="plotly_dark", height=460,
                paper_bgcolor="#0B0E14", plot_bgcolor="#0B0E14",
                title=f"{meta.well_name} — Decline Curve Fit (R²={meta.r_squared:.3f})",
                xaxis_title="", yaxis_title="BOE / day",
                legend=dict(orientation="h"),
                margin=dict(l=10, r=10, t=50, b=10),
            )
            st.plotly_chart(fig, use_container_width=True)

# ----- TAB 3 -------- TIER SEGMENTATION -----------------------------
with tab3:
    tiers = load_tiers()
    if tiers.empty:
        st.info("Run `make analyze` to generate tiers.")
    else:
        col1, col2 = st.columns([1, 2])
        with col1:
            fig = px.pie(
                tiers, values="n_wells", names="tier_label", hole=0.55,
                color_discrete_sequence=["#F5C518", "#5CC8FF", "#8B5CF6", "#FF6B6B"],
            )
            fig.update_layout(template="plotly_dark",
                              paper_bgcolor="#0B0E14",
                              showlegend=True, height=360,
                              margin=dict(l=10, r=10, t=10, b=10))
            st.plotly_chart(fig, use_container_width=True)
        with col2:
            fig = px.bar(
                tiers, x="tier_label", y="avg_boe_per_ft",
                color="tier_label",
                color_discrete_sequence=["#F5C518", "#5CC8FF", "#8B5CF6", "#FF6B6B"],
                labels={"avg_boe_per_ft": "Avg BOE/lateral-ft (last 30d)",
                        "tier_label": ""},
            )
            fig.update_layout(template="plotly_dark", showlegend=False,
                              paper_bgcolor="#0B0E14", plot_bgcolor="#0B0E14",
                              height=360, margin=dict(l=10, r=10, t=10, b=10))
            st.plotly_chart(fig, use_container_width=True)

# ----- TAB 4 -------- ACTION LIST -----------------------------------
with tab4:
    if ACTION_DF.empty:
        st.success("No underperformers detected. Field is humming.")
    else:
        st.dataframe(
            ACTION_DF.assign(
                iforest_score=lambda d: d["iforest_score"].round(3),
                residual_z=lambda d: d["residual_z"].round(2),
                boe_30d=lambda d: d["boe_30d"].round(0),
                qi_bopd=lambda d: d["qi_bopd"].round(0),
                di_per_year=lambda d: d["di_per_year"].round(3),
                eur_bbl=lambda d: d["eur_bbl"].round(0),
            ).rename(columns={
                "well_name": "Well", "field_name": "Field",
                "operator_name": "Operator",
                "iforest_score": "IF score", "residual_z": "Residual z",
                "boe_30d": "BOE/d (30d)", "qi_bopd": "qi (bopd)",
                "di_per_year": "Di /yr", "eur_bbl": "EUR (bbl)",
            }),
            use_container_width=True, hide_index=True,
        )
        st.caption(
            "Triage rule: IsolationForest score > 0.65 AND mean residual < -10% "
            "vs Arps hyperbolic forecast over last 90 days."
        )
