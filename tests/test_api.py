"""Модуль проверки API скоринга"""

# pylint: disable=protected-access

from __future__ import annotations

from unittest.mock import patch

import joblib
import numpy as np
import pytest
from fastapi.testclient import TestClient
from sklearn.linear_model import LogisticRegression

import api.deps as deps_mod
from api.main import app
from src.data.clean import FEATURE_COLUMNS


@pytest.fixture(scope="module", name="model_bundle")
def fixture_model_bundle(tmp_path_factory):
    """Функция подготовки тестового бандла логистической регрессии

    Args:
        tmp_path_factory: Фабрика временных каталогов pytest

    Returns:
        tuple: Путь к файлу модели и словарь бандла
    """
    rng = np.random.default_rng(42)
    x = rng.normal(size=(200, len(FEATURE_COLUMNS)))
    y = (x[:, 0] + x[:, 3] > 0.5).astype(int)
    model = LogisticRegression(max_iter=500).fit(x, y)
    path = tmp_path_factory.mktemp("model") / "model.joblib"
    bundle = {
        "model": model,
        "feature_columns": FEATURE_COLUMNS,
        "model_name": "logreg_test",
        "target": "serious_dlqin2yrs",
    }
    joblib.dump(bundle, path)
    return path, bundle


@pytest.fixture(name="client")
def fixture_client(model_bundle):
    """Функция подготовки тестового клиента API с подменой модели и хранилищ

    Args:
        model_bundle (tuple): Путь к модели и словарь бандла

    Returns:
        TestClient: Клиент FastAPI с подменёнными зависимостями
    """
    _, bundle = model_bundle

    def _load(_path=None):
        """Вспомогательная функция подмены загрузки бандла модели

        Args:
            _path: Путь к файлу модели

        Returns:
            dict: Бандл модели
        """
        return bundle

    with (
        patch("api.deps.load_model_bundle", side_effect=_load),
        patch("api.deps.predict_proba_one") as pred,
        patch("api.deps.online_fs.ping", return_value=True),
        patch("api.deps.get_engine") as engine,
    ):
        pred.return_value = (0.22, 1.5)

        class _Conn:
            """Соединение-заглушка PostgreSQL"""

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def execute(self, *_args, **_kwargs):
                """Метод имитации выполнения SQL

                Args:
                    _args: Позиционные аргументы вызова
                    _kwargs: Именованные аргументы вызова

                Returns:
                    None: Пустой результат
                """
                return None

        class _Eng:
            """Движок-заглушка PostgreSQL"""

            def connect(self):
                """Метод открытия соединения-заглушки

                Returns:
                    _Conn: Соединение без обращений к базе
                """
                return _Conn()

        engine.return_value = _Eng()
        # reset cached bundle
        deps_mod._bundle = bundle
        yield TestClient(app)
        deps_mod._bundle = None


def test_healthcheck(client: TestClient) -> None:
    """Функция проверки ответа healthcheck со статусом ok

    Args:
        client (TestClient): Тестовый клиент API скоринга
    """
    response = client.get("/healthcheck")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_score_approve(client: TestClient, score_payload: dict) -> None:
    """Функция проверки одобрения скоринга и контракта ответа

    Args:
        client (TestClient): Тестовый клиент API скоринга
        score_payload (dict): Валидный запрос скоринга
    """
    payload = score_payload | {"num_dependents": 1}
    response = client.post("/v1/score", json=payload)
    assert response.status_code == 200
    body = response.json()
    assert body["decision"] == "approve"
    assert body["latency_ms"] < 200
    assert "default_probability" in body
    assert body["age_group"] == "30-44"


def test_score_validation_error(client: TestClient) -> None:
    """Функция проверки ответа 422 на неполный запрос скоринга

    Args:
        client (TestClient): Тестовый клиент API скоринга
    """
    response = client.post("/v1/score", json={"age": 10})
    assert response.status_code == 422
