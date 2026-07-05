-- ============================================================================
-- TalentLens — Analytical SQL (hand-written, runs against warehouse.db)
-- ----------------------------------------------------------------------------
-- These queries reproduce the core insights directly in SQL (SQLite dialect).
-- They double as a "show your SQL" artifact for interviews.
-- Run any of them:  sqlite3 warehouse.db < sql/metrics.sql
-- ============================================================================


-- 1) Headline KPIs -----------------------------------------------------------
SELECT metric, value FROM kpi_summary;


-- 2) Recruiting funnel: overall step-by-step conversion ----------------------
--    Where is the biggest drop-off? (the bottleneck to fix first)
SELECT stage, count, pct_of_applied, step_conversion
FROM funnel_overall;


-- 3) Source of hire: which channel yields hires most efficiently? -------------
--    Referrals convert far better and accept offers more often.
SELECT source,
       applications,
       hires,
       hire_rate,
       offer_accept_rate,
       avg_time_to_fill
FROM source_performance
ORDER BY hire_rate DESC;


-- 4) Attrition driver check: engagement vs. attrition ------------------------
--    Low-engagement employees churn multiples more than high-engagement ones.
SELECT eng_bucket, employees, attrition_rate
FROM engagement_vs_attrition
ORDER BY eng_bucket;


-- 5) Attrition hotspots by department ----------------------------------------
SELECT department, headcount, attrition_rate, avg_engagement
FROM attrition_by_dept
ORDER BY attrition_rate DESC;


-- 6) Diversity funnel: interview -> offer conversion by gender ---------------
--    Equal interview rates but an unexplained offer-stage gap = action item.
SELECT gender, applied, interview_rate, interview_to_offer, hire_rate
FROM diversity_funnel
ORDER BY hire_rate DESC;


-- 7) Early-tenure risk: attrition by tenure band -----------------------------
--    Confirms the classic "first-year" attrition spike.
SELECT tenure_band, headcount, attrition_rate
FROM attrition_by_tenure;


-- 8) BONUS — computed straight from the raw tables (no pre-agg) ---------------
--    Avg time-to-fill by department, hires only, ranked slowest first.
SELECT department,
       COUNT(*)                          AS hires,
       ROUND(AVG(time_to_fill_days), 1)  AS avg_time_to_fill_days
FROM applications
WHERE hired = 1
GROUP BY department
ORDER BY avg_time_to_fill_days DESC;


-- 9) BONUS — high performers who left (regret attrition) ---------------------
--    The people you least wanted to lose: strong performers who attrited.
SELECT department,
       COUNT(*)                       AS regret_exits,
       ROUND(AVG(engagement_score),2) AS avg_engagement_at_exit
FROM employees
WHERE is_attrited = 1 AND performance_rating >= 4
GROUP BY department
ORDER BY regret_exits DESC;
