"""Модуль очистки сырых данных и сборки признаков"""

from __future__ import annotations

from typing import Any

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

HIGH_UTIL_THRESHOLD = 0.7

MODEL_CLIP_SPECS: dict[str, tuple[float, float]] = {
    "revolving_util": (0.0, 10.0),
    "age": (18.0, 100.0),
    "past_due_30_59": (0.0, 20.0),
    "debt_ratio": (0.0, 10.0),
    "monthly_income": (0.0, 1e7),
    "num_open_loans": (0.0, 50.0),
    "times_90_late": (0.0, 20.0),
    "real_estate_loans": (0.0, 20.0),
    "past_due_60_89": (0.0, 20.0),
    "num_dependents": (0.0, 20.0),
}

RAW_CLIP_SPECS = {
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


def clean_frame(frame: pd.DataFrame) -> pd.DataFrame:
    """
    Функция очистки пропусков, дубликатов и выбросов

    Args:
        frame (pd.DataFrame): Сырые данные заёмщиков

    Returns:
        pd.DataFrame: Очищенная таблица
    """
    out = frame.copy()
    out = out.drop_duplicates(subset=["id"], keep="first")
    income_median = out["monthly_income"].median()
    out["monthly_income"] = out["monthly_income"].fillna(income_median)
    out["number_of_dependents"] = out["number_of_dependents"].fillna(0).astype(int)
    out["serious_dlqin2yrs"] = out["serious_dlqin2yrs"].fillna(0).astype(int)

    for col, (lo, hi) in RAW_CLIP_SPECS.items():
        out[col] = out[col].clip(lo, hi)

    return out


def clip_score_features(features: dict[str, Any]) -> dict[str, Any]:
    """
    Функция обрезки признаков скоринга до границ обучения

    Args:
        features (dict[str, Any]): Признаки одного клиента

    Returns:
        dict[str, Any]: Признаки после обрезки выбросов
    """
    out = dict(features)
    for key, (lo, hi) in MODEL_CLIP_SPECS.items():
        if key not in out or out[key] is None:
            continue

        value = float(out[key])
        out[key] = min(max(value, lo), hi)

    return out


def derive_score_features(features: dict[str, Any]) -> dict[str, Any]:
    """
    Функция обрезки и расчёта производных признаков для инференса

    Args:
        features (dict[str, Any]): Признаки одного клиента

    Returns:
        dict[str, Any]: Признаки модели
    """
    out = clip_score_features(features)
    dependents = max(int(out.get("num_dependents") or 0), 1)
    out["income_per_dependent"] = float(out["monthly_income"]) / dependents
    out["total_past_due"] = int(
        float(out["past_due_30_59"]) + float(out["times_90_late"]) + float(out["past_due_60_89"])
    )
    out["high_util_flag"] = int(float(out["revolving_util"]) > HIGH_UTIL_THRESHOLD)
    out["age"] = int(out["age"])
    out["past_due_30_59"] = int(out["past_due_30_59"])
    out["num_open_loans"] = int(out["num_open_loans"])
    out["times_90_late"] = int(out["times_90_late"])
    out["real_estate_loans"] = int(out["real_estate_loans"])
    out["past_due_60_89"] = int(out["past_due_60_89"])
    out["num_dependents"] = int(out["num_dependents"])

    return out


def build_features(frame: pd.DataFrame) -> pd.DataFrame:
    """
    Функция построения признаков модели и производных колонок

    Args:
        frame (pd.DataFrame): Сырые данные заёмщиков

    Returns:
        pd.DataFrame: Таблица признаков
    """
    cleaned = clean_frame(frame)
    features = pd.DataFrame(
        {
            "id": cleaned["id"],
            TARGET_COLUMN: cleaned["serious_dlqin2yrs"],
            "revolving_util": cleaned["revolving_utilization_of_unsecured_lines"],
            "age": cleaned["age"].astype(int),
            "past_due_30_59": cleaned["number_of_time_30_59_days_past_due_not_worse"].astype(int),
            "debt_ratio": cleaned["debt_ratio"],
            "monthly_income": cleaned["monthly_income"],
            "num_open_loans": cleaned["number_of_open_credit_lines_and_loans"].astype(int),
            "times_90_late": cleaned["number_of_times_90_days_late"].astype(int),
            "real_estate_loans": cleaned["number_real_estate_loans_or_lines"].astype(int),
            "past_due_60_89": cleaned["number_of_time_60_89_days_past_due_not_worse"].astype(int),
            "num_dependents": cleaned["number_of_dependents"].astype(int),
        }
    )
    features["income_per_dependent"] = features["monthly_income"] / features["num_dependents"].clip(lower=1)
    features["total_past_due"] = (
        features["past_due_30_59"] + features["times_90_late"] + features["past_due_60_89"]
    )
    features["high_util_flag"] = (features["revolving_util"] > HIGH_UTIL_THRESHOLD).astype(int)

    return features
