"""Тесты Kafka producer helpers."""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from streaming import producer


def test_fetch_events() -> None:
    engine = MagicMock()
    conn = MagicMock()
    engine.connect.return_value.__enter__.return_value = conn
    engine.connect.return_value.__exit__.return_value = False
    row = MagicMock()
    row.__iter__ = lambda self: iter(())
    mapping = {
        "entity_id": 1,
        "revolving_util": 0.1,
        "debt_ratio": 0.2,
        "monthly_income": 1000,
        "age": 30,
        "num_open_loans": 1,
        "total_past_due": 0,
        "income_per_dependent": 1000,
        "high_util_flag": 0,
        "key_rate": 16.0,
    }
    conn.execute.return_value.mappings.return_value.all.return_value = [mapping]
    with patch("streaming.producer.get_engine", return_value=engine):
        events = producer.fetch_events(limit=1)
    assert events[0]["entity_id"] == 1


@pytest.mark.asyncio
async def test_send_with_retries_success() -> None:
    prod = AsyncMock()
    await producer._send_with_retries(prod, "credit.events", {"entity_id": 1})
    prod.send_and_wait.assert_awaited()


@pytest.mark.asyncio
async def test_produce_events() -> None:
    fake_producer = AsyncMock()
    fake_producer.start = AsyncMock()
    fake_producer.stop = AsyncMock()
    fake_producer.flush = AsyncMock()
    fake_producer.send_and_wait = AsyncMock()

    with (
        patch("streaming.producer.fetch_events", return_value=[{"entity_id": 1, "x": 1}]),
        patch("streaming.producer.AIOKafkaProducer", return_value=fake_producer),
        patch("streaming.producer.get_settings") as settings,
    ):
        settings.return_value.kafka_bootstrap_servers = "localhost:9092"
        settings.return_value.kafka_topic = "credit.events"
        n = await producer.produce_events(limit=1)
    assert n == 1
