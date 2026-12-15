"""Модуль проверки записи события потока без Kafka"""

from unittest.mock import patch

from streaming.consumer import persist_event


def test_persist_event_writes_pg_and_redis(snapshot_engine: tuple, stream_event: dict) -> None:
    """Функция проверки записи события в Postgres и Redis

    Args:
        snapshot_engine (tuple): Движок Postgres и соединение транзакции
        stream_event (dict): Событие потока признаков
    """
    engine, conn = snapshot_engine

    with (
        patch("streaming.consumer.get_engine", return_value=engine),
        patch("streaming.consumer.put_features") as put,
    ):
        persist_event(stream_event)
        conn.execute.assert_called_once()
        put.assert_called_once()
        args = put.call_args[0]
        assert args[0] == 7
        assert args[1]["age"] == 33
