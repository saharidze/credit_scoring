"""Модуль проверки онлайн-хранилища признаков и записи потока событий"""

import json
from unittest.mock import MagicMock, patch

import pytest

from src.feature_store import online
from streaming import consumer
from streaming.consumer import consume_forever, persist_event
from tests.stubs import STREAM_EVENT as EVENT
from tests.stubs import FakeConsumer, kafka_message


def test_online_get_missing_returns_none() -> None:
    """Функция проверки пустого чтения отсутствующего ключа признаков"""
    fake = MagicMock()
    fake.get.return_value = None
    with patch("src.feature_store.online.get_redis_client", return_value=fake):
        assert online.get_features(404) is None
    fake.get.assert_called_once_with("fs:entity:404")


def test_online_put_uses_key_and_keeps_only_snapshot_features() -> None:
    """Функция проверки ключа записи и отсечения лишних полей снимка"""
    fake = MagicMock()
    with patch("src.feature_store.online.get_redis_client", return_value=fake):
        online.put_features(5, {"age": 30, "password": "x", "key_rate": None})
    key, raw = fake.set.call_args[0]
    assert key == online.feature_key(5) == "fs:entity:5"
    assert json.loads(raw) == {"age": 30, "key_rate": None}


def test_online_put_overwrites_previous_value() -> None:
    """Функция проверки перезаписи предыдущего снимка признаков"""
    store: dict[str, str] = {}
    fake = MagicMock()
    fake.set.side_effect = store.__setitem__
    fake.get.side_effect = store.get
    with patch("src.feature_store.online.get_redis_client", return_value=fake):
        online.put_features(1, {"age": 30})
        online.put_features(1, {"age": 31})
        assert online.get_features(1) == {"age": 31}


def test_ping_true_when_redis_answers() -> None:
    """Функция проверки ответа ping при доступном Redis"""
    fake = MagicMock()
    fake.ping.return_value = True
    with patch("src.feature_store.online.get_redis_client", return_value=fake):
        assert online.ping() is True


def test_get_redis_client_uses_settings() -> None:
    """Функция проверки параметров клиента Redis из настроек"""
    with patch("src.feature_store.online.redis.Redis") as redis_cls:
        online.get_redis_client()
    assert redis_cls.call_args.kwargs["decode_responses"] is True


def test_persist_event_pg_params_and_redis_payload(snapshot_engine: tuple) -> None:
    """Функция проверки параметров записи события в Postgres и Redis

    Args:
        snapshot_engine (tuple): Движок Postgres и соединение транзакции
    """
    engine, conn = snapshot_engine
    with (
        patch("streaming.consumer.get_engine", return_value=engine),
        patch("streaming.consumer.put_features") as put,
    ):
        persist_event(EVENT)
    sql, params = conn.execute.call_args[0]
    assert "ON CONFLICT (entity_id) DO UPDATE" in str(sql)
    assert params["entity_id"] == 7
    assert params["revolving_util"] == 0.4 and isinstance(params["age"], int)
    entity_id, features = put.call_args[0]
    assert entity_id == 7 and features["age"] == 33 and features["key_rate"] == 16.0
    assert "entity_id" not in features


def test_persist_event_key_rate_optional(snapshot_engine: tuple) -> None:
    """Функция проверки пустой ключевой ставки в снимке признаков

    Args:
        snapshot_engine (tuple): Движок Postgres и соединение транзакции
    """
    engine = snapshot_engine[0]
    event = {k: v for k, v in EVENT.items() if k != "key_rate"}
    with (
        patch("streaming.consumer.get_engine", return_value=engine),
        patch("streaming.consumer.put_features") as put,
    ):
        persist_event(event)
    assert put.call_args[0][1]["key_rate"] is None


def test_persist_event_pg_failure_skips_redis(snapshot_engine: tuple) -> None:
    """Функция проверки пропуска Redis при ошибке записи в Postgres

    Args:
        snapshot_engine (tuple): Движок Postgres и соединение транзакции
    """
    engine, conn = snapshot_engine
    conn.execute.side_effect = RuntimeError("pg")
    with (
        patch("streaming.consumer.get_engine", return_value=engine),
        patch("streaming.consumer.put_features") as put,
    ):
        with pytest.raises(RuntimeError):
            persist_event(EVENT)
    put.assert_not_called()


def test_persist_event_missing_field_raises_before_io() -> None:
    """Функция проверки ошибки до обращения к базе при неполном событии"""
    with (
        patch("streaming.consumer.get_engine") as get_engine,
        patch("streaming.consumer.put_features") as put,
    ):
        with pytest.raises(KeyError):
            persist_event({"entity_id": 1})
    get_engine.assert_not_called()
    put.assert_not_called()


async def test_consume_forever_commits_after_persist() -> None:
    """Функция проверки коммита оффсета после успешной записи события"""
    fake = FakeConsumer([kafka_message(10, EVENT), kafka_message(11, EVENT)])
    calls: list[str] = []
    with (
        patch.object(consumer, "AIOKafkaConsumer", return_value=fake),
        patch.object(consumer, "persist_event", side_effect=lambda e: calls.append("persist")),
    ):
        fake.commit.side_effect = lambda *_: calls.append("commit")
        processed = await consume_forever(max_messages=2)
    assert processed == 2
    assert calls == ["persist", "commit", "persist", "commit"]
    assert list(fake.commit.call_args[0][0].values()) == [12]
    fake.stop.assert_awaited_once()


async def test_consume_forever_no_commit_when_persist_fails() -> None:
    """Функция проверки отсутствия коммита при ошибке записи события"""
    fake = FakeConsumer([kafka_message(1, EVENT)])
    with (
        patch.object(consumer, "AIOKafkaConsumer", return_value=fake),
        patch.object(consumer, "persist_event", side_effect=RuntimeError("boom")),
    ):
        with pytest.raises(RuntimeError):
            await consume_forever()
    fake.commit.assert_not_awaited()
    fake.stop.assert_awaited_once()
