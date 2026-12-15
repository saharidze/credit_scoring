"""Модуль offline-хранилища признаков в PostgreSQL"""

from __future__ import annotations

from typing import Any

from sqlalchemy import text

from src.utils.db import get_engine

SNAPSHOT_FEATURES = (
    "revolving_util",
    "debt_ratio",
    "monthly_income",
    "age",
    "num_open_loans",
    "total_past_due",
    "income_per_dependent",
    "high_util_flag",
    "key_rate",
)


def materialize_snapshot() -> int:
    """
    Функция материализации снимка из слоёв features и enriched

    Returns:
        int: Число записанных строк
    """
    engine = get_engine()
    with engine.begin() as conn:
        result = conn.execute(text("SELECT feature_store.backfill_from_features()"))

        return int(result.scalar() or 0)


def get_offline_features(entity_id: int) -> dict[str, Any] | None:
    """
    Функция чтения признаков сущности из offline-хранилища

    Args:
        entity_id (int): Идентификатор сущности

    Returns:
        dict[str, Any] | None: Признаки сущности или None
    """
    engine = get_engine()
    cols = ", ".join(SNAPSHOT_FEATURES)
    query = text(
        f"SELECT entity_id, {cols}, updated_at "
        "FROM feature_store.feature_snapshot WHERE entity_id = :entity_id"
    )
    with engine.connect() as conn:
        row = conn.execute(query, {"entity_id": entity_id}).mappings().first()

    return dict(row) if row else None


def list_offline_sample(limit: int = 100) -> list[dict[str, Any]]:
    """
    Функция выборки сэмпла из offline-хранилища

    Args:
        limit (int): Максимум строк

    Returns:
        list[dict[str, Any]]: Строки снимка
    """
    engine = get_engine()
    cols = ", ".join(SNAPSHOT_FEATURES)
    query = text(f"SELECT entity_id, {cols} FROM feature_store.feature_snapshot LIMIT :limit")
    with engine.connect() as conn:
        rows = conn.execute(query, {"limit": limit}).mappings().all()

    return [dict(row) for row in rows]
