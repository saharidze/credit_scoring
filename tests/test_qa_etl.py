"""Модуль проверки очистки и сборки признаков ETL"""

import numpy as np
import pandas as pd
import pytest

from src.data.clean import FEATURE_COLUMNS, TARGET_COLUMN, build_features, clean_frame


def _frame() -> pd.DataFrame:
    """Вспомогательная функция сборки кадра с пропусками и выбросами

    Returns:
        pd.DataFrame: Сырые строки с дублем id и пустыми значениями
    """
    return pd.DataFrame(
        {
            "id": [1, 2, 3, 3],
            "serious_dlqin2yrs": [0, None, 1, 1],
            "revolving_utilization_of_unsecured_lines": [0.5, 0.9, -1.0, -1.0],
            "age": [10, 45, 150, 150],
            "number_of_time_30_59_days_past_due_not_worse": [1, 0, 99, 99],
            "debt_ratio": [0.3, 0.4, 500.0, 500.0],
            "monthly_income": [4000.0, None, 6000.0, 6000.0],
            "number_of_open_credit_lines_and_loans": [2, 3, 100, 100],
            "number_of_times_90_days_late": [0, 1, 99, 99],
            "number_real_estate_loans_or_lines": [0, 1, 50, 50],
            "number_of_time_60_89_days_past_due_not_worse": [2, 0, 99, 99],
            "number_of_dependents": [4, None, 0, 0],
        }
    )


def test_clean_fills_income_with_median_and_target_with_zero() -> None:
    """Функция проверки заполнения дохода медианой и цели нулём"""
    cleaned = clean_frame(_frame()).set_index("id")
    assert cleaned.loc[2, "monthly_income"] == 5000.0  # median(4000, 6000)
    assert cleaned.loc[2, "serious_dlqin2yrs"] == 0
    assert cleaned.loc[2, "number_of_dependents"] == 0
    assert cleaned.isna().sum().sum() == 0


def test_clean_clips_outliers_to_bounds() -> None:
    """Функция проверки обрезки выбросов по границам"""
    cleaned = clean_frame(_frame()).set_index("id")
    assert cleaned.loc[1, "age"] == 18
    assert cleaned.loc[3, "age"] == 100
    assert cleaned.loc[3, "revolving_utilization_of_unsecured_lines"] == 0
    assert cleaned.loc[3, "debt_ratio"] == 10
    assert cleaned.loc[3, "number_of_open_credit_lines_and_loans"] == 50
    assert cleaned.loc[3, "number_of_times_90_days_late"] == 20


def test_clean_does_not_mutate_input() -> None:
    """Функция проверки неизменности входного кадра при очистке"""
    frame = _frame()
    before = frame.copy()
    clean_frame(frame)
    pd.testing.assert_frame_equal(frame, before)


def test_build_features_derived_values() -> None:
    """Функция проверки производных значений признаков"""
    features = build_features(_frame()).set_index("id")
    assert TARGET_COLUMN in features.columns
    # id=1: 4 иждивенца → 4000/4; total_past_due = 1+0+2; util 0.5 → flag 0
    assert features.loc[1, "income_per_dependent"] == 1000.0
    assert features.loc[1, "total_past_due"] == 3
    assert features.loc[1, "high_util_flag"] == 0
    # id=2: 0 иждивенцев → делитель 1 (без деления на 0); util 0.9 → flag 1
    assert features.loc[2, "income_per_dependent"] == 5000.0
    assert features.loc[2, "high_util_flag"] == 1
    assert np.isfinite(features["income_per_dependent"]).all()
    # id=3: клиппинг 20+20+20
    assert features.loc[3, "total_past_due"] == 60


def test_build_features_has_all_model_columns_no_nulls_and_unique_ids() -> None:
    """Функция проверки состава колонок, пропусков и уникальности id"""
    features = build_features(_frame())
    assert set(FEATURE_COLUMNS) <= set(features.columns)
    assert features[FEATURE_COLUMNS].isna().sum().sum() == 0
    assert features["id"].is_unique
    assert len(features) == 3


@pytest.mark.parametrize("util,flag", [(0.7, 0), (0.7001, 1), (0.0, 0)])
def test_high_util_flag_boundary(util: float, flag: int) -> None:
    """Функция проверки границы флага высокой утилизации

    Args:
        util (float): Утилизация возобновляемого лимита
        flag (int): Ожидаемое значение флага
    """
    frame = _frame().iloc[:1].copy()
    frame["revolving_utilization_of_unsecured_lines"] = util
    assert build_features(frame)["high_util_flag"].iloc[0] == flag
