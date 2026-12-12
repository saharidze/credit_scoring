"""Модуль очистки и feature engineering."""

import pandas as pd

FEATURE_COLUMNS = [
    "revolving_util",
    "age",
    "past_due_30_59",
    "debt_ratio",
    "monthly_income",
    "num_open_loans",
    "times_90_late",
    "real_estate_loans",
    "past_due_60_89",
    "num_dependents",
    "income_per_dependent",
    "total_past_due",
    "high_util_flag",
]

TARGET_COLUMN = "serious_dlqin2yrs"


def clean_frame(frame: pd.DataFrame) -> pd.DataFrame:
    """Функция очистки пропусков, дубликатов и выбросов."""
    out = frame.copy()
    out = out.drop_duplicates(subset=["id"], keep="first")
    income_median = out["monthly_income"].median()
    out["monthly_income"] = out["monthly_income"].fillna(income_median)
    out["number_of_dependents"] = out["number_of_dependents"].fillna(0).astype(int)
    out["serious_dlqin2yrs"] = out["serious_dlqin2yrs"].fillna(0).astype(int)

    clip_specs = {
        "revolving_utilization_of_unsecured_lines": (0, 10),
        "age": (18, 100),
        "debt_ratio": (0, 10),
        "number_of_time_30_59_days_past_due_not_worse": (0, 20),
        "number_of_times_90_days_late": (0, 20),
        "number_of_time_60_89_days_past_due_not_worse": (0, 20),
        "number_of_open_credit_lines_and_loans": (0, 50),
        "number_real_estate_loans_or_lines": (0, 20),
        "number_of_dependents": (0, 20),
    }
    for col, (lo, hi) in clip_specs.items():
        out[col] = out[col].clip(lo, hi)
    return out


def build_features(frame: pd.DataFrame) -> pd.DataFrame:
    """Функция построения ML-признаков и производных колонок."""
    cleaned = clean_frame(frame)
    features = pd.DataFrame(
        {
            "id": cleaned["id"],
            TARGET_COLUMN: cleaned["serious_dlqin2yrs"],
            "revolving_util": cleaned["revolving_utilization_of_unsecured_lines"],
            "age": cleaned["age"].astype(int),
            "past_due_30_59": cleaned[
                "number_of_time_30_59_days_past_due_not_worse"
            ].astype(int),
            "debt_ratio": cleaned["debt_ratio"],
            "monthly_income": cleaned["monthly_income"],
            "num_open_loans": cleaned["number_of_open_credit_lines_and_loans"].astype(
                int
            ),
            "times_90_late": cleaned["number_of_times_90_days_late"].astype(int),
            "real_estate_loans": cleaned["number_real_estate_loans_or_lines"].astype(
                int
            ),
            "past_due_60_89": cleaned[
                "number_of_time_60_89_days_past_due_not_worse"
            ].astype(int),
            "num_dependents": cleaned["number_of_dependents"].astype(int),
        }
    )
    features["income_per_dependent"] = features["monthly_income"] / features[
        "num_dependents"
    ].clip(lower=1)
    features["total_past_due"] = (
        features["past_due_30_59"]
        + features["times_90_late"]
        + features["past_due_60_89"]
    )
    features["high_util_flag"] = (features["revolving_util"] > 0.7).astype(int)
    return features
