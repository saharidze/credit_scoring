"""Тесты streaming persist logic без Kafka."""

from unittest.mock import MagicMock, patch

from streaming.consumer import persist_event


def test_persist_event_writes_pg_and_redis() -> None:
    engine = MagicMock()
    conn = MagicMock()
    engine.begin.return_value.__enter__.return_value = conn
    engine.begin.return_value.__exit__.return_value = False

    with (
        patch("streaming.consumer.get_engine", return_value=engine),
        patch("streaming.consumer.put_features") as put,
    ):
        persist_event(
            {
                "entity_id": 7,
                "revolving_util": 0.4,
                "debt_ratio": 0.2,
                "monthly_income": 4500,
                "age": 33,
                "num_open_loans": 5,
                "total_past_due": 1,
                "income_per_dependent": 4500,
                "high_util_flag": 0,
                "key_rate": 16.0,
            }
        )
        conn.execute.assert_called_once()
        put.assert_called_once()
        args = put.call_args[0]
        assert args[0] == 7
        assert args[1]["age"] == 33
