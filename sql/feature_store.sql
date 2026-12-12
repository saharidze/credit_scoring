-- Offline feature store: entity-keyed historical features
CREATE TABLE IF NOT EXISTS feature_store.entity_features (
    entity_id       INTEGER NOT NULL,
    feature_name    TEXT NOT NULL,
    feature_value   DOUBLE PRECISION NOT NULL,
    event_ts        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (entity_id, feature_name)
);

CREATE INDEX IF NOT EXISTS idx_entity_features_entity
    ON feature_store.entity_features (entity_id);

CREATE TABLE IF NOT EXISTS feature_store.feature_snapshot (
    entity_id       INTEGER PRIMARY KEY,
    revolving_util  DOUBLE PRECISION NOT NULL,
    debt_ratio      DOUBLE PRECISION NOT NULL,
    monthly_income  DOUBLE PRECISION NOT NULL,
    age             INTEGER NOT NULL,
    num_open_loans  INTEGER NOT NULL,
    total_past_due  INTEGER NOT NULL,
    income_per_dependent DOUBLE PRECISION NOT NULL,
    high_util_flag  SMALLINT NOT NULL,
    key_rate        DOUBLE PRECISION,
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Backfill historical feature rows from features layer
CREATE OR REPLACE FUNCTION feature_store.backfill_from_features()
RETURNS INTEGER
LANGUAGE plpgsql
AS $$
DECLARE
    inserted_count INTEGER;
BEGIN
    INSERT INTO feature_store.entity_features (entity_id, feature_name, feature_value, event_ts)
    SELECT id, 'revolving_util', revolving_util, NOW() FROM features.credit_features
    UNION ALL
    SELECT id, 'debt_ratio', debt_ratio, NOW() FROM features.credit_features
    UNION ALL
    SELECT id, 'monthly_income', monthly_income, NOW() FROM features.credit_features
    UNION ALL
    SELECT id, 'age', age::DOUBLE PRECISION, NOW() FROM features.credit_features
    UNION ALL
    SELECT id, 'num_open_loans', num_open_loans::DOUBLE PRECISION, NOW() FROM features.credit_features
    UNION ALL
    SELECT id, 'total_past_due', total_past_due::DOUBLE PRECISION, NOW() FROM features.credit_features
    ON CONFLICT (entity_id, feature_name) DO UPDATE SET
        feature_value = EXCLUDED.feature_value,
        event_ts = EXCLUDED.event_ts;

    GET DIAGNOSTICS inserted_count = ROW_COUNT;

    INSERT INTO feature_store.feature_snapshot (
        entity_id, revolving_util, debt_ratio, monthly_income, age,
        num_open_loans, total_past_due, income_per_dependent, high_util_flag, key_rate
    )
    SELECT
        f.id, f.revolving_util, f.debt_ratio, f.monthly_income, f.age,
        f.num_open_loans, f.total_past_due, f.income_per_dependent, f.high_util_flag,
        e.key_rate
    FROM features.credit_features f
    LEFT JOIN enriched.credit_features e ON e.id = f.id
    ON CONFLICT (entity_id) DO UPDATE SET
        revolving_util = EXCLUDED.revolving_util,
        debt_ratio = EXCLUDED.debt_ratio,
        monthly_income = EXCLUDED.monthly_income,
        age = EXCLUDED.age,
        num_open_loans = EXCLUDED.num_open_loans,
        total_past_due = EXCLUDED.total_past_due,
        income_per_dependent = EXCLUDED.income_per_dependent,
        high_util_flag = EXCLUDED.high_util_flag,
        key_rate = EXCLUDED.key_rate,
        updated_at = NOW();

    RETURN inserted_count;
END;
$$;
