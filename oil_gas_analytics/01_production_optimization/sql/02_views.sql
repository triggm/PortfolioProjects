-- =====================================================================
-- 02_views.sql — silver/gold analytical views
-- =====================================================================
SET search_path = ogx, public;

-- 1) Calendar-complete production with BOE — daily grain
CREATE OR REPLACE VIEW v_daily_production_boe AS
SELECT
    p.well_id,
    p.prod_date,
    COALESCE(p.oil_bbl, 0)                                AS oil_bbl,
    COALESCE(p.gas_mcf, 0)                                AS gas_mcf,
    COALESCE(p.water_bbl, 0)                              AS water_bbl,
    COALESCE(p.oil_bbl, 0) + COALESCE(p.gas_mcf, 0) / 6.0 AS boe,
    COALESCE(p.downtime_hr, 0)                            AS downtime_hr,
    -- downtime-adjusted rate (24h equivalent)
    CASE WHEN COALESCE(p.downtime_hr,0) < 24
         THEN (COALESCE(p.oil_bbl,0) + COALESCE(p.gas_mcf,0)/6.0)
              * 24.0 / GREATEST(24.0 - COALESCE(p.downtime_hr,0), 0.5)
         ELSE 0 END                                       AS boe_24h_adj
FROM fact_daily_production p;

-- 2) Rolling 30-day boe per well (window function)
CREATE OR REPLACE VIEW v_well_rolling_30d AS
SELECT
    well_id,
    prod_date,
    AVG(boe)         OVER w AS boe_30d_avg,
    AVG(boe_24h_adj) OVER w AS boe_24h_30d_avg,
    SUM(boe)         OVER w AS boe_30d_sum
FROM v_daily_production_boe
WINDOW w AS (
    PARTITION BY well_id
    ORDER BY prod_date
    ROWS BETWEEN 29 PRECEDING AND CURRENT ROW
);

-- 3) Latest decline fit per well (lateral join idiom)
CREATE OR REPLACE VIEW v_latest_decline_fit AS
SELECT w.well_id,
       lf.model_form, lf.qi_bopd, lf.di_per_year, lf.b_factor,
       lf.r_squared, lf.eur_bbl, lf.fitted_at
FROM   dim_well w
LEFT JOIN LATERAL (
    SELECT *
    FROM fact_decline_fit f
    WHERE f.well_id = w.well_id AND f.fit_status = 'ok'
    ORDER BY f.r_squared DESC, f.fitted_at DESC
    LIMIT 1
) lf ON TRUE;

-- 4) Action list — current underperformers
CREATE OR REPLACE VIEW v_action_list AS
SELECT
    w.well_id, w.api14, w.well_name,
    f.field_name, op.operator_name,
    a.iforest_score, a.residual_z,
    r.boe_24h_30d_avg AS boe_30d,
    lf.qi_bopd, lf.di_per_year, lf.eur_bbl
FROM   fact_anomaly_score a
JOIN   dim_well        w  ON w.well_id  = a.well_id
JOIN   dim_field       f  ON f.field_id = w.field_id
JOIN   dim_operator    op ON op.operator_id = w.operator_id
LEFT  JOIN v_latest_decline_fit lf ON lf.well_id = w.well_id
LEFT  JOIN LATERAL (
    SELECT boe_24h_30d_avg
    FROM v_well_rolling_30d r
    WHERE r.well_id = w.well_id
    ORDER BY r.prod_date DESC LIMIT 1
) r ON TRUE
WHERE  a.is_underperformer
  AND  a.score_run_id = (SELECT score_run_id
                         FROM fact_anomaly_score
                         ORDER BY scored_at DESC LIMIT 1);

-- 5) Executive KPI view (materialized for the dashboard)
DROP MATERIALIZED VIEW IF EXISTS mv_exec_kpis;
CREATE MATERIALIZED VIEW mv_exec_kpis AS
WITH latest AS (
    SELECT well_id, MAX(prod_date) AS last_date
    FROM   fact_daily_production WHERE oil_bbl IS NOT NULL
    GROUP  BY well_id
),
recent AS (
    SELECT r.well_id, r.boe_24h_30d_avg
    FROM   v_well_rolling_30d r
    JOIN   latest l ON l.well_id = r.well_id AND l.last_date = r.prod_date
)
SELECT
    (SELECT COUNT(*) FROM dim_well WHERE status='PRODUCING') AS active_wells,
    (SELECT COALESCE(SUM(boe_24h_30d_avg),0) FROM recent)     AS field_boe_per_day,
    (SELECT COALESCE(SUM(eur_bbl),0)         FROM v_latest_decline_fit) AS portfolio_eur_bbl,
    (SELECT COUNT(*) FROM v_action_list)                       AS underperformer_count;
CREATE UNIQUE INDEX ON mv_exec_kpis ((1));
