"""Модуль публикатора событий кредитного скоринга из PostgreSQL"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
from typing import Any

from aiokafka import AIOKafkaProducer
from aiokafka.errors import KafkaError
from sqlalchemy import text

from src.utils.config import get_settings
from src.utils.db import get_engine

logger = logging.getLogger(__name__)


async def _send_with_retries(
    producer: AIOKafkaProducer,
    topic: str,
    payload: dict[str, Any],
    retries: int = 3,
) -> None:
    """
    Вспомогательная функция асинхронной отправки сообщения с повторами

    Args:
        producer (AIOKafkaProducer): Продюсер Kafka
        topic (str): Имя топика
        payload (dict[str, Any]): Тело события
        retries (int): Число попыток отправки
    """
    data = json.dumps(payload).encode("utf-8")
    key = str(payload.get("entity_id", "")).encode("utf-8")
    for attempt in range(1, retries + 1):
        try:
            await producer.send_and_wait(topic, value=data, key=key)
            return
        except KafkaError:
            logger.exception("produce failed attempt=%s", attempt)
            await asyncio.sleep(0.5 * attempt)
        except Exception:  # pylint: disable=broad-exception-caught
            logger.exception("unexpected produce failure attempt=%s", attempt)
            await asyncio.sleep(0.5 * attempt)
    raise RuntimeError(f"Failed to produce after {retries} retries")


def fetch_events(limit: int = 100) -> list[dict[str, Any]]:
    """
    Функция выборки событий из снимка признаков

    Args:
        limit (int): Максимум строк

    Returns:
        list[dict[str, Any]]: События для публикации
    """
    engine = get_engine()
    query = text("""
        SELECT entity_id, revolving_util, debt_ratio, monthly_income, age,
               num_open_loans, total_past_due, income_per_dependent,
               high_util_flag, key_rate
        FROM feature_store.feature_snapshot
        ORDER BY entity_id
        LIMIT :limit
        """)
    with engine.connect() as conn:
        rows = conn.execute(query, {"limit": limit}).mappings().all()

    return [dict(row) for row in rows]


async def produce_events(limit: int = 100) -> int:
    """
    Функция асинхронной публикации событий в Kafka

    Args:
        limit (int): Максимум событий

    Returns:
        int: Число опубликованных событий
    """
    settings = get_settings()
    events = fetch_events(limit=limit)
    producer = AIOKafkaProducer(
        bootstrap_servers=settings.kafka_bootstrap_servers,
        acks="all",
        retry_backoff_ms=500,
    )
    await producer.start()
    try:
        for event in events:
            payload = {"event_type": "feature_update", **event}
            await _send_with_retries(producer, settings.kafka_topic, payload)
        await producer.flush()
    finally:
        await producer.stop()
    logger.info("produced %s events", len(events))
    return len(events)


def main() -> None:
    """Функция запуска CLI публикатора Kafka"""
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=100)
    args = parser.parse_args()
    logging.basicConfig(level=get_settings().log_level)
    asyncio.run(produce_events(limit=args.limit))


if __name__ == "__main__":
    main()
