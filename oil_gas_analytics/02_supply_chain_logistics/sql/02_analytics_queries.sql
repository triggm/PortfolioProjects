-- =====================================================================
-- 02_analytics_queries.sql — senior SQL for midstream logistics
-- =====================================================================
SET search_path = scl, public;

-- Q1. Pipeline utilisation (rolling 7-day) vs nameplate
WITH daily_flow AS (
    SELECT pipeline_id, move_date, SUM(barrels) AS bbl
    FROM   fact_pipeline_movement
    GROUP  BY pipeline_id, move_date
)
SELECT  p.pipeline_name, d.move_date,
        AVG(d.bbl) OVER (
            PARTITION BY p.pipeline_id ORDER BY d.move_date
            ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
        )                                        AS bbl_7d_avg,
        100.0 * AVG(d.bbl) OVER (
            PARTITION BY p.pipeline_id ORDER BY d.move_date
            ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
        ) / NULLIF(p.capacity_bpd,0)             AS utilisation_pct
FROM    daily_flow d
JOIN    dim_pipeline p ON p.pipeline_id = d.pipeline_id;

-- Q2. Tank turnover days = inventory / 7-day avg outflow
WITH outflow AS (
    SELECT t.terminal_id, m.move_date, SUM(m.barrels) AS bbl
    FROM   fact_pipeline_movement m
    JOIN   dim_pipeline p ON p.pipeline_id = m.pipeline_id
    JOIN   dim_terminal t ON t.terminal_id = p.origin_id
    GROUP  BY t.terminal_id, m.move_date
), avg_out AS (
    SELECT terminal_id, move_date,
           AVG(bbl) OVER (
              PARTITION BY terminal_id ORDER BY move_date
              ROWS BETWEEN 6 PRECEDING AND CURRENT ROW) AS avg7
    FROM outflow
)
SELECT  i.snapshot_date, t.terminal_name,
        SUM(i.barrels)                 AS inv_bbl,
        a.avg7                         AS avg_outflow_7d,
        ROUND(SUM(i.barrels) / NULLIF(a.avg7,0), 1) AS turnover_days
FROM    fact_tank_inventory i
JOIN    dim_terminal t   ON t.terminal_id = i.terminal_id
LEFT JOIN avg_out a      ON a.terminal_id = i.terminal_id AND a.move_date = i.snapshot_date
GROUP  BY i.snapshot_date, t.terminal_name, a.avg7
ORDER  BY i.snapshot_date, t.terminal_name;

-- Q3. Slate alignment — refinery feed family share vs declared optimal
WITH share AS (
    SELECT  u.refinery_id, u.run_date, g.family,
            SUM(u.feed_bbl) AS bbl,
            SUM(SUM(u.feed_bbl)) OVER (PARTITION BY u.refinery_id, u.run_date) AS total
    FROM    fact_unit_throughput u
    JOIN    dim_crude_grade g USING (grade_id)
    GROUP   BY u.refinery_id, u.run_date, g.family
)
SELECT refinery_id, run_date, family, bbl,
       ROUND(100.0 * bbl / total, 2) AS pct_of_feed
FROM   share
ORDER  BY refinery_id, run_date, pct_of_feed DESC;

-- Q4. Demurrage hot list — voyages > 95th percentile cost
WITH p AS (
    SELECT PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY demurrage_usd) AS p95
    FROM fact_marine_shipment
)
SELECT vessel_name, origin_id, destination_id, demurrage_usd, laycan_start, discharge_date
FROM   fact_marine_shipment, p
WHERE  demurrage_usd > p.p95
ORDER  BY demurrage_usd DESC;
