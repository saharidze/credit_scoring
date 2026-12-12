"""QA: online feature store (Redis) и streaming persist_event (PG + Redis)."""

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.feature_store import online
from streaming import consumer
from streaming.consumer import consume_forever, persist_event

EVENT = {
    "entity_id": "7",
    "revolving_util": "0.4",
    "debt_ratio": 0.2,
    "monthly_income": 4500,
    "age": 33.0,
    "num_open_loans": 5,
    "total_past_due": 1,
    "income_per_dependent": 4500,
    "high_util_flag": 0,
    "key_rate": 16.0,
}


def _engine():
    engine = MagicMock()
    conn = MagicMock()
    engine.begin.return_value.__enter__.return_value = conn
    engine.begin.return_value.__exit__.return_value = False
    return engine, conn


def test_online_get_missing_returns_none() -> None:
    fake = MagicMock()
    fake.get.return_value = None
    with patch("src.feature_store.online.get_redis_client", return_value=fake):
        assert online.get_features(404) is None
    fake.get.assert_called_once_with("fs:entity:404")


def test_online_put_uses_key_and_keeps_only_snapshot_features() -> None:
    fake = MagicMock()
    with patch("src.feature_store.online.get_redis_client", return_value=fake):
        online.put_features(5, {"age": 30, "password": "x", "key_rate": None})
    key, raw = fake.set.call_args[0]
    assert key == online.feature_key(5) == "fs:entity:5"
    assert json.loads(raw) == {"age": 30, "key_rate": None}


def test_online_put_overwrites_previous_value() -> None:
    store: dict[str, str] = {}
    fake = MagicMock()
    fake.set.side_effect = store.__setitem__
    fake.get.side_effect = store.get
    with patch("src.feature_store.online.get_redis_client", return_value=fake):
        online.put_features(1, {"age": 30})
        online.put_features(1, {"age": 31})
        assert online.get_features(1) == {"age": 31}


def test_ping_true_when_redis_answers() -> None:
    fake = MagicMock()
    fake.ping.return_value = True
    with patch("src.feature_store.online.get_redis_client", return_value=fake):
        assert online.ping() is True


def test_get_redis_client_uses_settings() -> None:
    with patch("src.feature_store.online.redis.Redis") as redis_cls:
        online.get_redis_client()
    assert redis_cls.call_args.kwargs["decode_responses"] is True


def test_persist_event_pg_params_and_redis_payload() -> None:
    engine, conn = _engine()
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


def test_persist_event_key_rate_optional() -> None:
    engine, conn = _engine()
    event = {k: v for k, v in EVENT.items() if k != "key_rate"}
    with (
        patch("streaming.consumer.get_engine", return_value=engine),
        patch("streaming.consumer.put_features") as put,
    ):
        persist_event(event)
    assert put.call_args[0][1]["key_rate"] is None


def test_persist_event_pg_failure_skips_redis() -> None:
    engine, conn = _engine()
    conn.execute.side_effect = RuntimeError("pg")
    with (
        patch("streaming.consumer.get_engine", return_value=engine),
        patch("streaming.consumer.put_features") as put,
    ):
        with pytest.raises(RuntimeError):
            persist_event(EVENT)
    put.assert_not_called()


def test_persist_event_missing_field_raises_before_io() -> None:
    with (
        patch("streaming.consumer.get_engine") as get_engine,
        patch("streaming.consumer.put_features") as put,
    ):
        with pytest.raises(KeyError):
            persist_event({"entity_id": 1})
    get_engine.assert_not_called()
    put.assert_not_called()


class _FakeConsumer:
    def __init__(self, messages):
        self._messages = messages
        self.start = AsyncMock()
        self.stop = AsyncMock()
        self.commit = AsyncMock()

    def __aiter__(self):
        return self._gen()

    async def _gen(self):
        for msg in self._messages:
            yield msg


def _msg(offset: int, event: dict):
    return MagicMock(
        topic="t", partition=0, offset=offset, value=json.dumps(event).encode("utf-8")
    )


async def test_consume_forever_commits_after_persist() -> None:
    fake = _FakeConsumer([_msg(10, EVENT), _msg(11, EVENT)])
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
    fake = _FakeConsumer([_msg(1, EVENT)])
    with (
        patch.object(consumer, "AIOKafkaConsumer", return_value=fake),
        patch.object(consumer, "persist_event", side_effect=RuntimeError("boom")),
    ):
        with pytest.raises(RuntimeError):
            await consume_forever()
    fake.commit.assert_not_awaited()
    fake.stop.assert_awaited_once()
