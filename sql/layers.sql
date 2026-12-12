-- Transform raw -> cleaned (clip outliers, fill nulls)
INSERT INTO cleaned.credit_applications (
    id, serious_dlqin2yrs, revolving_utilization_of_unsecured_lines, age,
    number_of_time_30_59_days_past_due_not_worse, debt_ratio, monthly_income,
    number_of_open_credit_lines_and_loans, number_of_times_90_days_late,
    number_real_estate_loans_or_lines, number_of_time_60_89_days_past_due_not_worse,
    number_of_dependents
)
SELECT
    id,
    COALESCE(serious_dlqin2yrs, 0),
    LEAST(GREATEST(COALESCE(revolving_utilization_of_unsecured_lines, 0), 0), 10),
    LEAST(GREATEST(COALESCE(age, 45), 18), 100),
    LEAST(COALESCE(number_of_time_30_59_days_past_due_not_worse, 0), 20),
    LEAST(GREATEST(COALESCE(debt_ratio, 0), 0), 10),
    COALESCE(monthly_income, (
        SELECT PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY monthly_income)
        FROM raw.credit_applications
        WHERE monthly_income IS NOT NULL
    )),
    LEAST(COALESCE(number_of_open_credit_lines_and_loans, 0), 50),
    LEAST(COALESCE(number_of_times_90_days_late, 0), 20),
    LEAST(COALESCE(number_real_estate_loans_or_lines, 0), 20),
    LEAST(COALESCE(number_of_time_60_89_days_past_due_not_worse, 0), 20),
    LEAST(GREATEST(COALESCE(number_of_dependents, 0)::INTEGER, 0), 20)
FROM raw.credit_applications
ON CONFLICT (id) DO UPDATE SET
    serious_dlqin2yrs = EXCLUDED.serious_dlqin2yrs,
    revolving_utilization_of_unsecured_lines = EXCLUDED.revolving_utilization_of_unsecured_lines,
    age = EXCLUDED.age,
    number_of_time_30_59_days_past_due_not_worse = EXCLUDED.number_of_time_30_59_days_past_due_not_worse,
    debt_ratio = EXCLUDED.debt_ratio,
    monthly_income = EXCLUDED.monthly_income,
    number_of_open_credit_lines_and_loans = EXCLUDED.number_of_open_credit_lines_and_loans,
    number_of_times_90_days_late = EXCLUDED.number_of_times_90_days_late,
    number_real_estate_loans_or_lines = EXCLUDED.number_real_estate_loans_or_lines,
    number_of_time_60_89_days_past_due_not_worse = EXCLUDED.number_of_time_60_89_days_past_due_not_worse,
    number_of_dependents = EXCLUDED.number_of_dependents,
    cleaned_at = NOW();

-- cleaned -> features (derived columns)
INSERT INTO features.credit_features (
    id, serious_dlqin2yrs, revolving_util, age, past_due_30_59, debt_ratio,
    monthly_income, num_open_loans, times_90_late, real_estate_loans,
    past_due_60_89, num_dependents, income_per_dependent, total_past_due, high_util_flag
)
SELECT
    id,
    serious_dlqin2yrs,
    revolving_utilization_of_unsecured_lines,
    age,
    number_of_time_30_59_days_past_due_not_worse,
    debt_ratio,
    monthly_income,
    number_of_open_credit_lines_and_loans,
    number_of_times_90_days_late,
    number_real_estate_loans_or_lines,
    number_of_time_60_89_days_past_due_not_worse,
    number_of_dependents,
    monthly_income / GREATEST(number_of_dependents, 1),
    number_of_time_30_59_days_past_due_not_worse
        + number_of_times_90_days_late
        + number_of_time_60_89_days_past_due_not_worse,
    CASE WHEN revolving_utilization_of_unsecured_lines > 0.7 THEN 1 ELSE 0 END
FROM cleaned.credit_applications
ON CONFLICT (id) DO UPDATE SET
    serious_dlqin2yrs = EXCLUDED.serious_dlqin2yrs,
    revolving_util = EXCLUDED.revolving_util,
    age = EXCLUDED.age,
    past_due_30_59 = EXCLUDED.past_due_30_59,
    debt_ratio = EXCLUDED.debt_ratio,
    monthly_income = EXCLUDED.monthly_income,
    num_open_loans = EXCLUDED.num_open_loans,
    times_90_late = EXCLUDED.times_90_late,
    real_estate_loans = EXCLUDED.real_estate_loans,
    past_due_60_89 = EXCLUDED.past_due_60_89,
    num_dependents = EXCLUDED.num_dependents,
    income_per_dependent = EXCLUDED.income_per_dependent,
    total_past_due = EXCLUDED.total_past_due,
    high_util_flag = EXCLUDED.high_util_flag,
    created_at = NOW();
