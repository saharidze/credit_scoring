"""Модуль проверки офлайн-хранилища признаков"""

from unittest.mock import MagicMock, patch

from src.feature_store import offline


def test_get_offline_features_found() -> None:
    """Функция проверки чтения найденных офлайн-признаков"""
    engine = MagicMock()
    conn = MagicMock()
    engine.connect.return_value.__enter__.return_value = conn
    engine.connect.return_value.__exit__.return_value = False
    conn.execute.return_value.mappings.return_value.first.return_value = {
        "entity_id": 5,
        "age": 40,
    }
    with patch("src.feature_store.offline.get_engine", return_value=engine):
        row = offline.get_offline_features(5)
    assert row["entity_id"] == 5


def test_get_offline_features_missing() -> None:
    """Функция проверки отсутствия офлайн-признаков"""
    engine = MagicMock()
    conn = MagicMock()
    engine.connect.return_value.__enter__.return_value = conn
    engine.connect.return_value.__exit__.return_value = False
    conn.execute.return_value.mappings.return_value.first.return_value = None
    with patch("src.feature_store.offline.get_engine", return_value=engine):
        assert offline.get_offline_features(5) is None


def test_materialize_snapshot() -> None:
    """Функция проверки материализации снимка офлайн-признаков"""
    engine = MagicMock()
    conn = MagicMock()
    engine.begin.return_value.__enter__.return_value = conn
    engine.begin.return_value.__exit__.return_value = False
    conn.execute.return_value.scalar.return_value = 10
    with patch("src.feature_store.offline.get_engine", return_value=engine):
        assert offline.materialize_snapshot() == 10


def test_list_offline_sample() -> None:
    """Функция проверки выборки офлайн-признаков"""
    engine = MagicMock()
    conn = MagicMock()
    engine.connect.return_value.__enter__.return_value = conn
    engine.connect.return_value.__exit__.return_value = False
    conn.execute.return_value.mappings.return_value.all.return_value = [{"entity_id": 1}]
    with patch("src.feature_store.offline.get_engine", return_value=engine):
        rows = offline.list_offline_sample(limit=1)
    assert rows[0]["entity_id"] == 1
