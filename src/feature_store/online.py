"""Модуль online feature store (Redis)."""

from __future__ import annotations

import json
from functools import lru_cache
from typing import Any

import redis

from src.feature_store.offline import SNAPSHOT_FEATURES, list_offline_sample
from src.utils.config import get_settings

KEY_PREFIX = "fs:entity:"
REDIS_TIMEOUT_S = 0.05


@lru_cache(maxsize=1)
def get_redis_client() -> redis.Redis:
    """Функция создания клиента Redis с таймаутами."""
    settings = get_settings()
    return redis.Redis(
        host=settings.redis_host,
        port=settings.redis_port,
        db=settings.redis_db,
        decode_responses=True,
        socket_timeout=REDIS_TIMEOUT_S,
        socket_connect_timeout=REDIS_TIMEOUT_S,
    )


def reset_redis_client() -> None:
    """Функция сброса кэша клиента Redis."""
    get_redis_client.cache_clear()


def feature_key(entity_id: int) -> str:
    """Функция ключа сущности в Redis."""
    return f"{KEY_PREFIX}{entity_id}"


def put_features(entity_id: int, features: dict[str, Any]) -> None:
    """Функция записи признаков в online store."""
    client = get_redis_client()
    payload = {k: features.get(k) for k in SNAPSHOT_FEATURES if k in features}
    client.set(feature_key(entity_id), json.dumps(payload))


def get_features(entity_id: int) -> dict[str, Any] | None:
    """Функция чтения признаков из online store."""
    client = get_redis_client()
    raw = client.get(feature_key(entity_id))
    if not raw:
        return None
    return json.loads(raw)


def materialize_from_offline(limit: int = 10_000) -> int:
    """Функция материализации offline → online."""
    rows = list_offline_sample(limit=limit)
    for row in rows:
        entity_id = int(row.pop("entity_id"))
        put_features(entity_id, row)
    return len(rows)


def ping() -> bool:
    """Функция проверки доступности Redis."""
    try:
        return bool(get_redis_client().ping())
    except Exception:
        return False
