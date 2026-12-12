-- Logical schemas for credit scoring data layers
CREATE SCHEMA IF NOT EXISTS raw;
CREATE SCHEMA IF NOT EXISTS cleaned;
CREATE SCHEMA IF NOT EXISTS features;
CREATE SCHEMA IF NOT EXISTS enriched;
CREATE SCHEMA IF NOT EXISTS feature_store;

CREATE TABLE IF NOT EXISTS raw.credit_applications (
    id              INTEGER PRIMARY KEY,
    serious_dlqin2yrs SMALLINT,
    revolving_utilization_of_unsecured_lines DOUBLE PRECISION,
    age             INTEGER,
    number_of_time_30_59_days_past_due_not_worse INTEGER,
    debt_ratio      DOUBLE PRECISION,
    monthly_income  DOUBLE PRECISION,
    number_of_open_credit_lines_and_loans INTEGER,
    number_of_times_90_days_late INTEGER,
    number_real_estate_loans_or_lines INTEGER,
    number_of_time_60_89_days_past_due_not_worse INTEGER,
    number_of_dependents DOUBLE PRECISION,
    loaded_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS cleaned.credit_applications (
    id              INTEGER PRIMARY KEY,
    serious_dlqin2yrs SMALLINT NOT NULL,
    revolving_utilization_of_unsecured_lines DOUBLE PRECISION NOT NULL,
    age             INTEGER NOT NULL,
    number_of_time_30_59_days_past_due_not_worse INTEGER NOT NULL,
    debt_ratio      DOUBLE PRECISION NOT NULL,
    monthly_income  DOUBLE PRECISION NOT NULL,
    number_of_open_credit_lines_and_loans INTEGER NOT NULL,
    number_of_times_90_days_late INTEGER NOT NULL,
    number_real_estate_loans_or_lines INTEGER NOT NULL,
    number_of_time_60_89_days_past_due_not_worse INTEGER NOT NULL,
    number_of_dependents INTEGER NOT NULL,
    cleaned_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS features.credit_features (
    id              INTEGER PRIMARY KEY,
    serious_dlqin2yrs SMALLINT NOT NULL,
    revolving_util  DOUBLE PRECISION NOT NULL,
    age             INTEGER NOT NULL,
    past_due_30_59  INTEGER NOT NULL,
    debt_ratio      DOUBLE PRECISION NOT NULL,
    monthly_income  DOUBLE PRECISION NOT NULL,
    num_open_loans  INTEGER NOT NULL,
    times_90_late   INTEGER NOT NULL,
    real_estate_loans INTEGER NOT NULL,
    past_due_60_89  INTEGER NOT NULL,
    num_dependents  INTEGER NOT NULL,
    income_per_dependent DOUBLE PRECISION NOT NULL,
    total_past_due  INTEGER NOT NULL,
    high_util_flag  SMALLINT NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS enriched.credit_features (
    id              INTEGER PRIMARY KEY,
    serious_dlqin2yrs SMALLINT NOT NULL,
    revolving_util  DOUBLE PRECISION NOT NULL,
    age             INTEGER NOT NULL,
    past_due_30_59  INTEGER NOT NULL,
    debt_ratio      DOUBLE PRECISION NOT NULL,
    monthly_income  DOUBLE PRECISION NOT NULL,
    num_open_loans  INTEGER NOT NULL,
    times_90_late   INTEGER NOT NULL,
    real_estate_loans INTEGER NOT NULL,
    past_due_60_89  INTEGER NOT NULL,
    num_dependents  INTEGER NOT NULL,
    income_per_dependent DOUBLE PRECISION NOT NULL,
    total_past_due  INTEGER NOT NULL,
    high_util_flag  SMALLINT NOT NULL,
    key_rate        DOUBLE PRECISION,
    enriched_at     TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
