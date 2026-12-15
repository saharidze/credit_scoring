"""Модуль общих фикстур тестов скоринга"""

# pylint: disable=protected-access

from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

import api.deps as deps_mod
from api.main import app
from tests.stubs import BUNDLE, FEATURE_SNAPSHOT, SCORE_PAYLOAD, STREAM_EVENT, FakeEngine


@pytest.fixture(name="feature_snapshot")
def fixture_feature_snapshot() -> dict:
    """Функция подготовки снимка признаков сущности

    Returns:
        dict: Копия строки снимка с entity_id 1
    """
    return dict(FEATURE_SNAPSHOT)


@pytest.fixture(name="score_payload")
def fixture_score_payload() -> dict:
    """Функция подготовки тела запроса скоринга

    Returns:
        dict: Копия валидного запроса с двумя иждивенцами
    """
    return dict(SCORE_PAYLOAD)


@pytest.fixture(name="stream_event")
def fixture_stream_event() -> dict:
    """Функция подготовки события потока признаков

    Returns:
        dict: Копия события со строковым entity_id и дробным возрастом
    """
    return dict(STREAM_EVENT)


@pytest.fixture(name="snapshot_engine")
def fixture_snapshot_engine() -> tuple[MagicMock, MagicMock]:
    """Функция подготовки мока движка Postgres с транзакцией begin

    Returns:
        tuple[MagicMock, MagicMock]: Движок и соединение внутри транзакции
    """
    engine = MagicMock()
    conn = MagicMock()
    engine.begin.return_value.__enter__.return_value = conn
    engine.begin.return_value.__exit__.return_value = False
    return engine, conn


@pytest.fixture(name="client")
def fixture_client():
    """Функция подготовки тестового клиента API с подменой зависимостей скоринга

    Returns:
        TestClient: Клиент с моками предсказания и feature store
    """
    deps_mod._bundle = BUNDLE
    with (
        patch("api.deps.get_engine", return_value=FakeEngine()),
        patch("api.deps.online_fs.ping", return_value=True),
        patch("api.deps.online_fs.get_features", return_value=None) as get_fs,
        patch("api.deps.predict_proba_one", return_value=(0.1, 1.2)) as pred,
    ):
        test_client = TestClient(app)
        test_client.pred = pred
        test_client.get_fs = get_fs
        yield test_client
    deps_mod._bundle = None
