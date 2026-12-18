"""Модуль проверки загрузки ETL в Postgres с моком БД"""

from unittest.mock import MagicMock, patch

import pandas as pd

from src.etl_pipeline import (
    TRUNCATE_LAYERS_SQL,
    load_cleaned_to_postgres,
    load_enriched_to_postgres,
    load_features_to_postgres,
    load_raw_to_postgres,
    run_etl,
)


def _frame() -> pd.DataFrame:
    """Вспомогательная функция сборки синтетического кадра заёмщиков

    Returns:
        pd.DataFrame: Сырые колонки кредитной истории
    """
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
    """Вспомогательная функция сборки мока движка SQLAlchemy

    Returns:
        MagicMock: Движок с соединением внутри транзакции
    """
    engine = MagicMock()
    conn = MagicMock()
    engine.begin.return_value.__enter__.return_value = conn
    engine.begin.return_value.__exit__.return_value = False
    return engine


@patch("src.etl_pipeline.load_raw_frame", side_effect=_frame)
def test_load_raw(_mock) -> None:
    """Функция проверки загрузки сырых строк в Postgres

    Args:
        _mock (MagicMock): Подмена загрузки сырого кадра
    """
    assert load_raw_to_postgres(_engine(), limit=2) == 2


@patch("src.etl_pipeline.load_raw_frame", side_effect=_frame)
def test_load_cleaned(_mock) -> None:
    """Функция проверки загрузки очищенных строк в Postgres

    Args:
        _mock (MagicMock): Подмена загрузки сырого кадра
    """
    assert load_cleaned_to_postgres(_engine()) == 2


@patch("src.etl_pipeline.load_raw_frame", side_effect=_frame)
def test_load_features(_mock) -> None:
    """Функция проверки загрузки признаков в Postgres

    Args:
        _mock (MagicMock): Подмена загрузки сырого кадра
    """
    assert load_features_to_postgres(_engine()) == 2


@patch("src.etl_pipeline.fetch_key_rate", return_value=16.0)
@patch("src.etl_pipeline.load_raw_frame", side_effect=_frame)
def test_load_enriched(_raw, _rate) -> None:
    """Функция проверки загрузки обогащённых строк в Postgres

    Args:
        _raw (MagicMock): Подмена загрузки сырого кадра
        _rate (MagicMock): Подмена ключевой ставки
    """
    assert load_enriched_to_postgres(_engine(), key_rate=16.0) == 2


def test_run_etl_truncates_layers_before_load() -> None:
    """Функция проверки очистки слоёв перед повторной заливкой ETL"""
    engine = _engine()
    calls: list[str] = []
    conn = engine.begin.return_value.__enter__.return_value
    conn.execute.side_effect = lambda sql: calls.append(str(sql))

    def loader(*_args, **_kwargs) -> int:
        calls.append("load")
        return 2

    with (
        patch("src.etl_pipeline.apply_schema"),
        patch("src.etl_pipeline.get_engine", return_value=engine),
        patch("src.etl_pipeline.load_raw_to_postgres", side_effect=loader),
        patch("src.etl_pipeline.load_cleaned_to_postgres", side_effect=loader),
        patch("src.etl_pipeline.load_features_to_postgres", side_effect=loader),
        patch("src.etl_pipeline.load_enriched_to_postgres", side_effect=loader),
        patch("src.etl_pipeline.load_raw_frame", side_effect=_frame),
        patch("src.etl_pipeline.build_features"),
    ):
        counts = run_etl(limit=2, skip_download=True)

    assert counts == {"raw": 2, "cleaned": 2, "features": 2, "enriched": 2}
    assert calls[0] == TRUNCATE_LAYERS_SQL
    assert calls[1:5] == ["load"] * 4
