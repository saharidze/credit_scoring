"""Модуль ETL из CSV в слои PostgreSQL raw, cleaned, features и enriched"""

from __future__ import annotations

import argparse
import logging

from sqlalchemy import text
from sqlalchemy.engine import Engine

from src.data.clean import build_features, clean_frame
from src.data.download import download_dataset, load_raw_frame, write_sample
from src.enrichment.key_rate import fetch_key_rate
from src.utils.config import PROJECT_ROOT, get_settings
from src.utils.db import apply_schema, get_engine

logger = logging.getLogger(__name__)

RAW_COLUMNS = [
    "id",
    "serious_dlqin2yrs",
    "revolving_utilization_of_unsecured_lines",
    "age",
    "number_of_time_30_59_days_past_due_not_worse",
    "debt_ratio",
    "monthly_income",
    "number_of_open_credit_lines_and_loans",
    "number_of_times_90_days_late",
    "number_real_estate_loans_or_lines",
    "number_of_time_60_89_days_past_due_not_worse",
    "number_of_dependents",
]
TRUNCATE_LAYERS_SQL = (
    "TRUNCATE raw.credit_applications, cleaned.credit_applications, "
    "features.credit_features, enriched.credit_features"
)


def load_raw_to_postgres(engine: Engine, limit: int | None = None) -> int:
    """
    Функция загрузки сырого CSV в PostgreSQL

    Args:
        engine (Engine): Подключение SQLAlchemy
        limit (int | None): Максимум строк; None — все строки

    Returns:
        int: Число загруженных строк
    """
    frame = load_raw_frame()
    if limit is not None:
        frame = frame.head(limit)

    frame = frame[RAW_COLUMNS]
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE raw.credit_applications"))
        frame.to_sql(
            "credit_applications",
            conn,
            schema="raw",
            if_exists="append",
            index=False,
            method="multi",
            chunksize=1000,
        )

    return len(frame)


def load_cleaned_to_postgres(engine: Engine, limit: int | None = None) -> int:
    """
    Функция записи очищенного слоя в PostgreSQL

    Args:
        engine (Engine): Подключение SQLAlchemy
        limit (int | None): Максимум строк; None — все строки

    Returns:
        int: Число загруженных строк
    """
    frame = load_raw_frame()
    if limit is not None:
        frame = frame.head(limit)

    cleaned = clean_frame(frame)
    cleaned = cleaned.rename(
        columns={
            "revolving_utilization_of_unsecured_lines": ("revolving_utilization_of_unsecured_lines"),
        }
    )
    out = cleaned[
        [
            "id",
            "serious_dlqin2yrs",
            "revolving_utilization_of_unsecured_lines",
            "age",
            "number_of_time_30_59_days_past_due_not_worse",
            "debt_ratio",
            "monthly_income",
            "number_of_open_credit_lines_and_loans",
            "number_of_times_90_days_late",
            "number_real_estate_loans_or_lines",
            "number_of_time_60_89_days_past_due_not_worse",
            "number_of_dependents",
        ]
    ]
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE cleaned.credit_applications"))
        out.to_sql(
            "credit_applications",
            conn,
            schema="cleaned",
            if_exists="append",
            index=False,
            method="multi",
            chunksize=1000,
        )

    return len(out)


def load_features_to_postgres(engine: Engine, limit: int | None = None) -> int:
    """
    Функция записи слоя признаков в PostgreSQL

    Args:
        engine (Engine): Подключение SQLAlchemy
        limit (int | None): Максимум строк; None — все строки

    Returns:
        int: Число загруженных строк
    """
    frame = load_raw_frame()
    if limit is not None:
        frame = frame.head(limit)

    features = build_features(frame)
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE features.credit_features"))
        features.to_sql(
            "credit_features",
            conn,
            schema="features",
            if_exists="append",
            index=False,
            method="multi",
            chunksize=1000,
        )

    return len(features)


def load_enriched_to_postgres(
    engine: Engine,
    limit: int | None = None,
    key_rate: float | None = None,
) -> int:
    """
    Функция записи обогащённого слоя с макропризнаком key_rate

    Args:
        engine (Engine): Подключение SQLAlchemy
        limit (int | None): Максимум строк; None — все строки
        key_rate (float | None): Ключевая ставка; None — запрос к ЦБ

    Returns:
        int: Число загруженных строк
    """
    frame = load_raw_frame()
    if limit is not None:
        frame = frame.head(limit)

    features = build_features(frame)
    rate = key_rate if key_rate is not None else fetch_key_rate()
    features["key_rate"] = rate
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE enriched.credit_features"))
        features.to_sql(
            "credit_features",
            conn,
            schema="enriched",
            if_exists="append",
            index=False,
            method="multi",
            chunksize=1000,
        )

    return len(features)


def run_etl(limit: int | None = None, skip_download: bool = False) -> dict[str, int]:
    """
    Функция полного прогона ETL по всем слоям

    Args:
        limit (int | None): Максимум строк; None — все строки
        skip_download (bool): Пропустить скачивание датасета

    Returns:
        dict[str, int]: Число строк по слоям
    """
    if not skip_download:
        download_dataset()
        write_sample()

    apply_schema()
    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(text(TRUNCATE_LAYERS_SQL))
    counts = {
        "raw": load_raw_to_postgres(engine, limit=limit),
        "cleaned": load_cleaned_to_postgres(engine, limit=limit),
        "features": load_features_to_postgres(engine, limit=limit),
        "enriched": load_enriched_to_postgres(engine, limit=limit),
    }
    with engine.begin() as conn:
        conn.execute(text("SELECT feature_store.backfill_from_features()"))

    processed = PROJECT_ROOT / "data" / "processed" / "features.parquet"
    processed.parent.mkdir(parents=True, exist_ok=True)
    build_features(load_raw_frame() if limit is None else load_raw_frame().head(limit)).to_parquet(
        processed, index=False
    )
    logger.info("ETL finished: %s", counts)

    return counts


def main() -> None:
    """Функция запуска CLI полного прогона ETL"""
    parser = argparse.ArgumentParser(description="Credit scoring ETL")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--skip-download", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=get_settings().log_level)
    run_etl(limit=args.limit, skip_download=args.skip_download)


if __name__ == "__main__":
    main()
