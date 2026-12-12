-- Useful analytical queries

-- Target balance
SELECT serious_dlqin2yrs, COUNT(*) AS n,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS pct
FROM cleaned.credit_applications
GROUP BY 1
ORDER BY 1;

-- Age fairness buckets vs default rate
SELECT
    CASE
        WHEN age < 30 THEN '18-29'
        WHEN age < 45 THEN '30-44'
        WHEN age < 60 THEN '45-59'
        ELSE '60+'
    END AS age_bucket,
    COUNT(*) AS n,
    AVG(serious_dlqin2yrs::DOUBLE PRECISION) AS default_rate
FROM cleaned.credit_applications
GROUP BY 1
ORDER BY 1;

-- Top correlated numeric features (sample for docs)
SELECT
    corr(revolving_utilization_of_unsecured_lines, serious_dlqin2yrs::DOUBLE PRECISION) AS corr_util,
    corr(debt_ratio, serious_dlqin2yrs::DOUBLE PRECISION) AS corr_debt,
    corr(monthly_income, serious_dlqin2yrs::DOUBLE PRECISION) AS corr_income,
    corr(age::DOUBLE PRECISION, serious_dlqin2yrs::DOUBLE PRECISION) AS corr_age
FROM cleaned.credit_applications;

-- Feature store snapshot sample
SELECT * FROM feature_store.feature_snapshot LIMIT 10;
