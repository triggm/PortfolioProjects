-- =====================================================================
-- 02_analytics_queries.sql — trading risk senior SQL
-- =====================================================================
SET search_path = trk, public;

-- Q1. Daily log returns + 21d realised vol per instrument (window fns)
WITH px AS (
    SELECT instrument_id, trade_date, settle,
           LAG(settle) OVER (PARTITION BY instrument_id ORDER BY trade_date) AS prev_settle
    FROM   fact_market_close
), rets AS (
    SELECT instrument_id, trade_date, settle,
           LN(settle / NULLIF(prev_settle,0)) AS log_ret
    FROM px
)
SELECT instrument_id, trade_date, log_ret,
       STDDEV_SAMP(log_ret) OVER (
            PARTITION BY instrument_id ORDER BY trade_date
            ROWS BETWEEN 20 PRECEDING AND CURRENT ROW
       ) * SQRT(252) AS vol_21d_annualised
FROM rets;

-- Q2. Term-structure spread z-score (M1 vs M2 for WTI)
WITH legs AS (
    SELECT  i.symbol, i.contract_month, m.trade_date, m.settle,
            ROW_NUMBER() OVER (
              PARTITION BY i.symbol, m.trade_date ORDER BY i.contract_month
            ) AS rn
    FROM    dim_instrument i
    JOIN    fact_market_close m USING (instrument_id)
    WHERE   i.symbol = 'WTI'
), spread AS (
    SELECT  trade_date,
            MAX(CASE WHEN rn=2 THEN settle END)
              - MAX(CASE WHEN rn=1 THEN settle END) AS m2_m1
    FROM legs GROUP BY trade_date
)
SELECT  trade_date, m2_m1,
        AVG(m2_m1)        OVER w AS mu_252d,
        STDDEV_SAMP(m2_m1) OVER w AS sd_252d,
        (m2_m1 - AVG(m2_m1) OVER w) / NULLIF(STDDEV_SAMP(m2_m1) OVER w,0) AS zscore
FROM    spread
WINDOW w AS (ORDER BY trade_date ROWS BETWEEN 251 PRECEDING AND CURRENT ROW);

-- Q3. EIA inventory shock event study (next-5-day cum return after a > 2σ shock)
WITH eia AS (
    SELECT week_ending, value,
           value - LAG(value) OVER (ORDER BY week_ending) AS dwk,
           STDDEV_SAMP(value - LAG(value) OVER (ORDER BY week_ending))
              OVER (ORDER BY week_ending ROWS BETWEEN 51 PRECEDING AND CURRENT ROW) AS sd
    FROM fact_eia_weekly WHERE series_id = 'WCESTUS1'
), shocks AS (
    SELECT week_ending FROM eia WHERE ABS(dwk) > 2 * sd
), wti_ret AS (
    SELECT trade_date, settle,
           LN(settle / NULLIF(LAG(settle) OVER (ORDER BY trade_date),0)) AS r
    FROM fact_market_close m
    JOIN dim_instrument i USING (instrument_id)
    WHERE i.symbol='WTI' AND i.contract_month = (
        SELECT MIN(contract_month) FROM dim_instrument
        WHERE symbol='WTI' AND contract_month >= m.trade_date
    )
)
SELECT s.week_ending,
       SUM(w.r) FILTER (WHERE w.trade_date BETWEEN s.week_ending AND s.week_ending + INTERVAL '5 days')
         AS cum_5d_return
FROM   shocks s, wti_ret w
GROUP  BY s.week_ending;

-- Q4. VaR back-test breach count over rolling 250 days
SELECT book, obs_date,
       SUM(breach::int) OVER (
         PARTITION BY book ORDER BY obs_date
         ROWS BETWEEN 249 PRECEDING AND CURRENT ROW
       ) AS breaches_250d
FROM   fact_var_es;
