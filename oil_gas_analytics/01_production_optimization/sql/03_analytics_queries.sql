-- =====================================================================
-- 03_analytics_queries.sql
-- Senior-level SQL: window functions, CTEs, percentile, lateral joins.
-- Each block is self-contained; copy/paste into psql or a notebook.
-- =====================================================================
SET search_path = ogx, public;

-- ---------------------------------------------------------------------
-- Q1. Field-level monthly oil + gas with month-over-month change
--    Techniques: GROUP BY rollup (basin, field), LAG window, CTE
-- ---------------------------------------------------------------------
WITH monthly AS (
    SELECT
        f.basin,
        f.field_name,
        date_trunc('month', p.prod_date)::date AS month,
        SUM(p.oil_bbl)            AS oil_bbl,
        SUM(p.gas_mcf)            AS gas_mcf,
        SUM(p.oil_bbl + p.gas_mcf/6.0) AS boe
    FROM   fact_daily_production p
    JOIN   dim_well  w ON w.well_id  = p.well_id
    JOIN   dim_field f ON f.field_id = w.field_id
    GROUP  BY f.basin, f.field_name, date_trunc('month', p.prod_date)
)
SELECT
    basin, field_name, month, oil_bbl, gas_mcf, boe,
    boe - LAG(boe) OVER (PARTITION BY field_name ORDER BY month) AS boe_mom_delta,
    ROUND( 100.0 * (boe - LAG(boe) OVER (PARTITION BY field_name ORDER BY month))
                  / NULLIF(LAG(boe) OVER (PARTITION BY field_name ORDER BY month),0)
         , 2) AS boe_mom_pct
FROM monthly
ORDER BY basin, field_name, month;

-- ---------------------------------------------------------------------
-- Q2. Per-well decline rate from observed data (no model)
--    Technique: fit log-linear slope using regression aggregates
--      slope = (n·Σxy - Σx·Σy) / (n·Σx² - (Σx)²)   on log(boe) vs days
--    PostgreSQL: regr_slope() / regr_intercept() / regr_r2()
-- ---------------------------------------------------------------------
WITH base AS (
    SELECT  p.well_id,
            (p.prod_date - w.first_prod_date)::int AS days_on,
            p.oil_bbl + p.gas_mcf/6.0              AS boe
    FROM    fact_daily_production p
    JOIN    dim_well w ON w.well_id = p.well_id
    WHERE   p.oil_bbl IS NOT NULL AND p.oil_bbl > 0
      AND   p.downtime_hr < 6     -- exclude bad days
)
SELECT
    well_id,
    COUNT(*)                                    AS n_obs,
    regr_slope(LN(boe), days_on)                AS log_slope_per_day,
    -365.0 * regr_slope(LN(boe), days_on)       AS implied_di_per_year,
    regr_r2(LN(boe), days_on)                   AS r2
FROM   base
GROUP  BY well_id
HAVING COUNT(*) > 60
ORDER  BY implied_di_per_year DESC;

-- ---------------------------------------------------------------------
-- Q3. Top-decile vs bottom-decile productivity (boe/lateral_ft)
--    Techniques: NTILE, percentile_cont, normalized productivity
-- ---------------------------------------------------------------------
WITH first_year AS (
    SELECT  p.well_id,
            SUM(p.oil_bbl + p.gas_mcf/6.0) AS boe_yr1
    FROM    fact_daily_production p
    JOIN    dim_well w ON w.well_id = p.well_id
    WHERE   p.prod_date BETWEEN w.first_prod_date AND w.first_prod_date + INTERVAL '365 days'
    GROUP   BY p.well_id
), prod AS (
    SELECT  w.well_id, w.field_id,
            f.boe_yr1,
            f.boe_yr1 / NULLIF(w.lateral_length_ft,0) AS boe_per_ft
    FROM    first_year f JOIN dim_well w USING (well_id)
)
SELECT
    field_id,
    NTILE(10) OVER (PARTITION BY field_id ORDER BY boe_per_ft) AS decile,
    AVG(boe_per_ft)                                              AS avg_boe_per_ft,
    PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY boe_per_ft)      AS median_boe_per_ft
FROM prod
GROUP BY field_id, NTILE(10) OVER (PARTITION BY field_id ORDER BY boe_per_ft)
ORDER BY field_id, decile;

-- ---------------------------------------------------------------------
-- Q4. Cumulative production with EUR convergence indicator
--    Technique: SUM() OVER (running total) and CTE chain
-- ---------------------------------------------------------------------
WITH ts AS (
    SELECT  well_id, prod_date,
            (oil_bbl + gas_mcf/6.0)                              AS daily_boe,
            SUM(oil_bbl + gas_mcf/6.0)
                OVER (PARTITION BY well_id ORDER BY prod_date)   AS cum_boe
    FROM    fact_daily_production
    WHERE   oil_bbl IS NOT NULL
)
SELECT  ts.well_id, ts.prod_date, ts.cum_boe,
        lf.eur_bbl,
        ROUND(100.0 * ts.cum_boe / NULLIF(lf.eur_bbl,0), 2) AS pct_of_eur
FROM    ts
LEFT JOIN v_latest_decline_fit lf USING (well_id);

-- ---------------------------------------------------------------------
-- Q5. Find wells whose 30-day rolling boe is > 25 % below their fitted
--     decline forecast — the "real" underperformers in SQL form
-- ---------------------------------------------------------------------
WITH r AS (
    SELECT well_id, prod_date, boe_24h_30d_avg
    FROM   v_well_rolling_30d
), latest AS (
    SELECT DISTINCT ON (well_id) well_id, prod_date, boe_24h_30d_avg
    FROM   r ORDER BY well_id, prod_date DESC
), fcst AS (
    SELECT  l.well_id, l.prod_date, l.boe_24h_30d_avg AS observed,
            lf.qi_bopd / POWER(
                1 + lf.b_factor * lf.di_per_year *
                (l.prod_date - w.first_prod_date)/365.0,
                1.0/NULLIF(lf.b_factor,0)
            ) AS forecast
    FROM    latest l
    JOIN    dim_well w           ON w.well_id = l.well_id
    JOIN    v_latest_decline_fit lf ON lf.well_id = l.well_id
    WHERE   lf.model_form='hyperbolic' AND lf.b_factor > 0
)
SELECT  well_id, observed, forecast,
        100.0*(observed-forecast)/NULLIF(forecast,0) AS pct_gap
FROM    fcst
WHERE   observed < 0.75 * forecast
ORDER  BY pct_gap;
