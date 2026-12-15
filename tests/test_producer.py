"""Модуль проверки вспомогательных функций Kafka-продюсера"""

# pylint: disable=protected-access

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from streaming import producer


def test_fetch_events(feature_snapshot: dict) -> None:
    """Функция проверки выборки событий из базы

    Args:
        feature_snapshot (dict): Строка снимка признаков
    """
    engine = MagicMock()
    conn = MagicMock()
    engine.connect.return_value.__enter__.return_value = conn
    engine.connect.return_value.__exit__.return_value = False
    conn.execute.return_value.mappings.return_value.all.return_value = [feature_snapshot]
    with patch("streaming.producer.get_engine", return_value=engine):
        events = producer.fetch_events(limit=1)
    assert events[0]["entity_id"] == 1


@pytest.mark.asyncio
async def test_send_with_retries_success() -> None:
    """Функция проверки успешной отправки события с повторами"""
    prod = AsyncMock()
    await producer._send_with_retries(prod, "credit.events", {"entity_id": 1})
    prod.send_and_wait.assert_awaited()


@pytest.mark.asyncio
async def test_produce_events() -> None:
    """Функция проверки публикации событий в топик"""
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
