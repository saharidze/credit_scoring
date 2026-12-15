"""Модуль проверки очистки данных и сборки признаков"""

import pandas as pd

from src.data.clean import FEATURE_COLUMNS, TARGET_COLUMN, build_features, clean_frame


def _sample_frame() -> pd.DataFrame:
    """Вспомогательная функция сборки сырого кадра заёмщиков

    Returns:
        pd.DataFrame: Кадр с дубликатами, пропусками и выбросами
    """
    return pd.DataFrame(
        {
            "id": [1, 2, 2],
            "serious_dlqin2yrs": [0, 1, 1],
            "revolving_utilization_of_unsecured_lines": [0.1, 50.0, 50.0],
            "age": [25, 200, 200],
            "number_of_time_30_59_days_past_due_not_worse": [0, 1, 1],
            "debt_ratio": [0.3, 100.0, 100.0],
            "monthly_income": [5000.0, None, None],
            "number_of_open_credit_lines_and_loans": [3, 4, 4],
            "number_of_times_90_days_late": [0, 2, 2],
            "number_real_estate_loans_or_lines": [1, 0, 0],
            "number_of_time_60_89_days_past_due_not_worse": [0, 1, 1],
            "number_of_dependents": [None, 2, 2],
        }
    )


def test_clean_drops_duplicates_and_fills_nulls() -> None:
    """Функция проверки удаления дубликатов, заполнения пропусков и обрезки выбросов"""
    cleaned = clean_frame(_sample_frame())
    assert len(cleaned) == 2
    assert cleaned["monthly_income"].isna().sum() == 0
    assert cleaned["number_of_dependents"].isna().sum() == 0
    assert cleaned["revolving_utilization_of_unsecured_lines"].max() <= 10
    assert cleaned["age"].max() <= 100


def test_build_features_has_derived_columns() -> None:
    """Функция проверки производных колонок таблицы признаков"""
    features = build_features(_sample_frame())
    assert set(FEATURE_COLUMNS).issubset(features.columns)
    assert TARGET_COLUMN in features.columns
    assert (features["total_past_due"] >= 0).all()
    assert set(features["high_util_flag"].unique()).issubset({0, 1})
