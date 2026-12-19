-- European Industrial Early Warning System: Analytical SQL Queries
SET search_path TO eiews, public;

-- 1. Latest Risk Ranking by EU Country (for Dashboard Map & Country Leaderboard)
WITH latest_run AS (
    SELECT MAX(target_month) AS target_m, MAX(forecast_origin_date) AS origin_d
    FROM fact_early_warning_forecasts
)
SELECT
    f.country_code,
    c.name_pl AS country_name,
    COUNT(*) AS active_sectors,
    ROUND(AVG(f.prob_model_b_pct), 2) AS avg_decline_risk_pct,
    SUM(CASE WHEN f.prob_model_b_pct >= 65 THEN 1 ELSE 0 END) AS high_risk_sectors,
    SUM(CASE WHEN f.prob_model_b_pct < 35  THEN 1 ELSE 0 END) AS low_risk_sectors,
    ROUND(AVG(f.prob_model_b_pct - f.prob_model_a_pct), 2) AS avg_bcs_ppi_shift_pp
FROM fact_early_warning_forecasts f
JOIN latest_run lr
  ON f.target_month = lr.target_m AND f.forecast_origin_date = lr.origin_d
JOIN dim_countries c ON f.country_code = c.country_code
GROUP BY f.country_code, c.name_pl
ORDER BY avg_decline_risk_pct DESC;

-- 2. Top 20 Highest-Risk Country-Sector Alerts for Current Target Month
WITH latest_run AS (
    SELECT MAX(target_month) AS target_m, MAX(forecast_origin_date) AS origin_d
    FROM fact_early_warning_forecasts
)
SELECT
    f.country_code,
    c.name_pl AS country_name,
    f.sector_code,
    s.name_pl AS sector_name,
    f.horizon_used,
    f.prob_model_a_pct,
    f.prob_model_b_pct,
    f.risk_tier
FROM fact_early_warning_forecasts f
JOIN latest_run lr
  ON f.target_month = lr.target_m AND f.forecast_origin_date = lr.origin_d
JOIN dim_countries c ON f.country_code = c.country_code
JOIN dim_sectors s   ON f.sector_code  = s.sector_code
WHERE f.prob_model_b_pct >= 65.0
ORDER BY f.prob_model_b_pct DESC
LIMIT 20;

-- 3. Sector-Level Risk Heatmap Summary Across EU-18
WITH latest_run AS (
    SELECT MAX(target_month) AS target_m, MAX(forecast_origin_date) AS origin_d
    FROM fact_early_warning_forecasts
)
SELECT
    f.sector_code,
    s.name_pl AS sector_name,
    COUNT(*) AS reporting_countries,
    ROUND(AVG(f.prob_model_b_pct), 2) AS eu_avg_risk_pct,
    SUM(CASE WHEN f.prob_model_b_pct >= 65 THEN 1 ELSE 0 END) AS countries_in_red_alert
FROM fact_early_warning_forecasts f
JOIN latest_run lr
  ON f.target_month = lr.target_m AND f.forecast_origin_date = lr.origin_d
JOIN dim_sectors s ON f.sector_code = s.sector_code
GROUP BY f.sector_code, s.name_pl
ORDER BY eu_avg_risk_pct DESC;

-- 4. True Real-Time Vintage Brier Score Audit (once official IPI is backfilled)
SELECT
    DATE_TRUNC('quarter', target_month)::DATE AS target_quarter,
    horizon_used,
    COUNT(*) AS n_verified,
    ROUND(AVG(POWER((prob_model_a_pct / 100.0) - realized_y_decline, 2))::NUMERIC, 4) AS brier_model_a,
    ROUND(AVG(POWER((prob_model_b_pct / 100.0) - realized_y_decline, 2))::NUMERIC, 4) AS brier_model_b,
    ROUND(100.0 * AVG(CASE WHEN (prob_model_b_pct >= 50) = (realized_y_decline = 1) THEN 1 ELSE 0 END), 2) AS acc_model_b_pct
FROM fact_early_warning_forecasts
WHERE realized_y_decline IS NOT NULL
GROUP BY 1, 2
ORDER BY 1 DESC, 2;
