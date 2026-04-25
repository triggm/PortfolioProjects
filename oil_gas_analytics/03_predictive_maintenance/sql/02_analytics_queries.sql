-- =====================================================================
-- 02_analytics_queries.sql — predictive maintenance senior SQL
-- =====================================================================
SET search_path = pdm, public;

-- Q1. Latest-window mahalanobis distance per asset (lateral join idiom)
SELECT a.asset_tag, a.asset_class, w.window_end, w.mahalanobis
FROM   dim_asset a
LEFT  JOIN LATERAL (
    SELECT * FROM fact_event_window e
    WHERE  e.asset_id = a.asset_id
    ORDER  BY e.window_end DESC LIMIT 1
) w ON TRUE
ORDER BY w.mahalanobis DESC NULLS LAST;

-- Q2. "Islands" — contiguous high-vibration runs (run-length encoding)
WITH flagged AS (
    SELECT  asset_id, window_end, rms_vibration,
            CASE WHEN rms_vibration > 4.5 THEN 1 ELSE 0 END AS hot,
            ROW_NUMBER() OVER (PARTITION BY asset_id ORDER BY window_end)
              - ROW_NUMBER() OVER (PARTITION BY asset_id,
                                   CASE WHEN rms_vibration > 4.5 THEN 1 ELSE 0 END
                                   ORDER BY window_end) AS grp
    FROM fact_event_window
)
SELECT  asset_id, MIN(window_end) AS run_start, MAX(window_end) AS run_end,
        COUNT(*) AS n_windows, MAX(rms_vibration) AS peak_rms
FROM    flagged
WHERE   hot = 1
GROUP   BY asset_id, grp
HAVING  COUNT(*) >= 6           -- ≥ 6 hours of high vibration
ORDER  BY run_end DESC;

-- Q3. Time-to-failure labels for supervised learning
SELECT  e.asset_id, e.window_end,
        e.rms_vibration, e.bearing_temp_delta, e.fft_band_5_15hz,
        wo.failure_ts,
        EXTRACT(EPOCH FROM (wo.failure_ts - e.window_end))/3600.0 AS hours_to_failure,
        CASE WHEN wo.failure_ts <= e.window_end + INTERVAL '7 days'
             THEN 1 ELSE 0 END AS y_failure_7d
FROM    fact_event_window e
LEFT JOIN LATERAL (
    SELECT failure_ts FROM fact_work_order w
    WHERE  w.asset_id = e.asset_id AND w.failure_ts > e.window_end
    ORDER  BY w.failure_ts LIMIT 1
) wo ON TRUE;

-- Q4. Asset-class downtime hours per 1000 op-hours (KPI)
WITH op AS (
    SELECT  asset_id,
            EXTRACT(EPOCH FROM (MAX(window_end) - MIN(window_end)))/3600.0 AS op_hours
    FROM    fact_event_window GROUP BY asset_id
)
SELECT  a.asset_class,
        ROUND(SUM(w.downtime_hr) / NULLIF(SUM(op.op_hours)/1000, 0), 2) AS downtime_per_1000h
FROM    dim_asset a
JOIN    op ON op.asset_id = a.asset_id
LEFT JOIN fact_work_order w ON w.asset_id = a.asset_id
GROUP  BY a.asset_class;
