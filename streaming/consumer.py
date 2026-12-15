"""Модуль потребителя Kafka и записи в хранилище признаков"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
from typing import Any

from aiokafka import AIOKafkaConsumer, TopicPartition
from sqlalchemy import text

from src.feature_store.online import put_features
from src.utils.config import get_settings
from src.utils.db import get_engine

logger = logging.getLogger(__name__)


def persist_event(event: dict[str, Any]) -> None:
    """
    Функция атомарной записи события в снимок PostgreSQL и Redis

    Args:
        event (dict[str, Any]): Событие с признаками сущности
    """
    entity_id = int(event["entity_id"])
    features = {
        "revolving_util": float(event["revolving_util"]),
        "debt_ratio": float(event["debt_ratio"]),
        "monthly_income": float(event["monthly_income"]),
        "age": int(event["age"]),
        "num_open_loans": int(event["num_open_loans"]),
        "total_past_due": int(event["total_past_due"]),
        "income_per_dependent": float(event["income_per_dependent"]),
        "high_util_flag": int(event["high_util_flag"]),
        "key_rate": float(event["key_rate"]) if event.get("key_rate") is not None else None,
    }
    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(
            text("""
                INSERT INTO feature_store.feature_snapshot (
                    entity_id, revolving_util, debt_ratio, monthly_income, age,
                    num_open_loans, total_past_due, income_per_dependent,
                    high_util_flag, key_rate
                ) VALUES (
                    :entity_id, :revolving_util, :debt_ratio, :monthly_income, :age,
                    :num_open_loans, :total_past_due, :income_per_dependent,
                    :high_util_flag, :key_rate
                )
                ON CONFLICT (entity_id) DO UPDATE SET
                    revolving_util = EXCLUDED.revolving_util,
                    debt_ratio = EXCLUDED.debt_ratio,
                    monthly_income = EXCLUDED.monthly_income,
                    age = EXCLUDED.age,
                    num_open_loans = EXCLUDED.num_open_loans,
                    total_past_due = EXCLUDED.total_past_due,
                    income_per_dependent = EXCLUDED.income_per_dependent,
                    high_util_flag = EXCLUDED.high_util_flag,
                    key_rate = EXCLUDED.key_rate,
                    updated_at = NOW()
                """),
            {"entity_id": entity_id, **features},
        )

    put_features(entity_id, features)


async def consume_forever(max_messages: int | None = None) -> int:
    """
    Функция чтения Kafka с коммитом смещения после записи в хранилище

    Args:
        max_messages (int | None): Лимит сообщений; None — без лимита

    Returns:
        int: Число успешно обработанных сообщений
    """
    settings = get_settings()
    consumer = AIOKafkaConsumer(
        settings.kafka_topic,
        bootstrap_servers=settings.kafka_bootstrap_servers,
        group_id=settings.kafka_group_id,
        enable_auto_commit=False,
        auto_offset_reset="earliest",
    )
    await consumer.start()
    processed = 0
    try:
        async for msg in consumer:
            tp = TopicPartition(msg.topic, msg.partition)
            try:
                event = json.loads(msg.value.decode("utf-8"))
                await asyncio.to_thread(persist_event, event)
            except (ValueError, KeyError, TypeError):
                # poison message: пропуск + commit, иначе consumer застрянет навсегда
                logger.exception("poison message skipped partition=%s offset=%s", msg.partition, msg.offset)
                await consumer.commit({tp: msg.offset + 1})
                continue
            await consumer.commit({tp: msg.offset + 1})
            processed += 1
            logger.info("processed entity_id=%s offset=%s", event.get("entity_id"), msg.offset)
            if max_messages is not None and processed >= max_messages:
                break
    finally:
        await consumer.stop()

    return processed


def main() -> None:
    """Функция запуска CLI потребителя Kafka"""
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-messages", type=int, default=None)
    args = parser.parse_args()
    logging.basicConfig(level=get_settings().log_level)
    asyncio.run(consume_forever(max_messages=args.max_messages))


if __name__ == "__main__":
    main()
