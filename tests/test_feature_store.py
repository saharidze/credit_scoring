"""Тесты online feature store (Redis mock)."""

from unittest.mock import MagicMock, patch

from src.feature_store import online


def test_put_and_get_features() -> None:
    fake = MagicMock()
    store: dict[str, str] = {}

    def _set(key, value):
        store[key] = value

    def _get(key):
        return store.get(key)

    fake.set.side_effect = _set
    fake.get.side_effect = _get

    with patch("src.feature_store.online.get_redis_client", return_value=fake):
        online.put_features(
            42,
            {
                "revolving_util": 0.2,
                "debt_ratio": 0.3,
                "monthly_income": 5000,
                "age": 35,
                "num_open_loans": 4,
                "total_past_due": 0,
                "income_per_dependent": 5000,
                "high_util_flag": 0,
                "key_rate": 16.0,
            },
        )
        got = online.get_features(42)
        assert got is not None
        assert got["age"] == 35
        assert got["revolving_util"] == 0.2


def test_ping_false_on_error() -> None:
    with patch(
        "src.feature_store.online.get_redis_client",
        side_effect=RuntimeError("down"),
    ):
        assert online.ping() is False


def test_materialize_from_offline() -> None:
    rows = [
        {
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
    ]
    with (
        patch("src.feature_store.online.list_offline_sample", return_value=rows),
        patch("src.feature_store.online.put_features") as put,
    ):
        assert online.materialize_from_offline(limit=1) == 1
        put.assert_called_once()

