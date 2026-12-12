"""Тесты ETL с моком БД."""

from unittest.mock import MagicMock, patch

import pandas as pd

from src.etl_pipeline import (
    load_cleaned_to_postgres,
    load_enriched_to_postgres,
    load_features_to_postgres,
    load_raw_to_postgres,
)


def _frame() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "id": [1, 2],
            "serious_dlqin2yrs": [0, 1],
            "revolving_utilization_of_unsecured_lines": [0.1, 0.9],
            "age": [30, 40],
            "number_of_time_30_59_days_past_due_not_worse": [0, 1],
            "debt_ratio": [0.2, 0.4],
            "monthly_income": [4000.0, 5000.0],
            "number_of_open_credit_lines_and_loans": [3, 4],
            "number_of_times_90_days_late": [0, 1],
            "number_real_estate_loans_or_lines": [1, 0],
            "number_of_time_60_89_days_past_due_not_worse": [0, 0],
            "number_of_dependents": [0, 1],
        }
    )


def _engine() -> MagicMock:
    engine = MagicMock()
    conn = MagicMock()
    engine.begin.return_value.__enter__.return_value = conn
    engine.begin.return_value.__exit__.return_value = False
    return engine


@patch("src.etl_pipeline.load_raw_frame", side_effect=lambda: _frame())
def test_load_raw(_mock) -> None:
    assert load_raw_to_postgres(_engine(), limit=2) == 2


@patch("src.etl_pipeline.load_raw_frame", side_effect=lambda: _frame())
def test_load_cleaned(_mock) -> None:
    assert load_cleaned_to_postgres(_engine()) == 2


@patch("src.etl_pipeline.load_raw_frame", side_effect=lambda: _frame())
def test_load_features(_mock) -> None:
    assert load_features_to_postgres(_engine()) == 2


@patch("src.etl_pipeline.fetch_key_rate", return_value=16.0)
@patch("src.etl_pipeline.load_raw_frame", side_effect=lambda: _frame())
def test_load_enriched(_raw, _rate) -> None:
    assert load_enriched_to_postgres(_engine(), key_rate=16.0) == 2
