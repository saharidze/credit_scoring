"""Модуль проверки healthcheck, readycheck, валидации и веток скоринга"""

# pylint: disable=protected-access

from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

import api.deps as deps_mod
from api.main import app
from tests.stubs import BUNDLE
from tests.stubs import SCORE_PAYLOAD as PAYLOAD


class _BrokenEngine:
    """Движок-заглушка с отказом подключения к PostgreSQL"""

    def connect(self):
        """Метод отказа подключения к PostgreSQL"""
        raise RuntimeError("pg down")


def test_healthcheck_ok(client: TestClient) -> None:
    """Функция проверки ответа healthcheck со статусом ok

    Args:
        client (TestClient): Тестовый клиент API скоринга
    """
    response = client.get("/healthcheck")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readycheck_ready(client: TestClient) -> None:
    """Функция проверки ответа readycheck со статусом ready

    Args:
        client (TestClient): Тестовый клиент API скоринга
    """
    response = client.get("/readycheck")
    assert response.status_code == 200
    assert response.json() == {"status": "ready"}


def test_readycheck_postgres_down_503(client: TestClient) -> None:
    """Функция проверки ответа 503 readycheck при недоступном PostgreSQL

    Args:
        client (TestClient): Тестовый клиент API скоринга
    """
    with patch("api.deps.get_engine", return_value=_BrokenEngine()):
        response = client.get("/readycheck")
    assert response.status_code == 503
    assert response.json()["detail"] == "postgres unavailable"


def test_readycheck_redis_down_503(client: TestClient) -> None:
    """Функция проверки ответа 503 readycheck при недоступном Redis

    Args:
        client (TestClient): Тестовый клиент API скоринга
    """
    with patch("api.deps.online_fs.ping", return_value=False):
        response = client.get("/readycheck")
    assert response.status_code == 503
    assert response.json()["detail"] == "redis unavailable"


def test_readycheck_model_missing_503(client: TestClient) -> None:
    """Функция проверки ответа 503 readycheck при отсутствии модели

    Args:
        client (TestClient): Тестовый клиент API скоринга
    """
    deps_mod._bundle = None
    with patch("api.deps.load_model_bundle", side_effect=FileNotFoundError):
        response = client.get("/readycheck")
    assert response.status_code == 503
    assert response.json()["detail"] == "model unavailable"


def test_score_approve_contract_and_latency(client: TestClient) -> None:
    """Функция проверки контракта одобрения и верхней границы задержки

    Args:
        client (TestClient): Тестовый клиент API скоринга
    """
    response = client.post("/v1/score", json=PAYLOAD)
    assert response.status_code == 200
    body = response.json()
    assert body["default_probability"] == 0.1
    assert body["decision"] == "approve"
    assert body["threshold"] == 0.5
    assert body["model_name"] == "qa_model"
    assert body["features_source"] == "request"
    assert 0 <= body["latency_ms"] < 200


@pytest.mark.parametrize(
    "proba,decision",
    [(0.4999, "approve"), (0.5, "decline"), (0.97, "decline")],
)
def test_score_decision_threshold(client: TestClient, proba: float, decision: str) -> None:
    """Функция проверки порога решения approve и decline

    Args:
        client (TestClient): Тестовый клиент API скоринга
        proba (float): Вероятность дефолта
        decision (str): Ожидаемое решение
    """
    client.pred.return_value = (proba, 1.0)
    assert client.post("/v1/score", json=PAYLOAD).json()["decision"] == decision


def test_score_fills_derived_features(client: TestClient) -> None:
    """Функция проверки заполнения производных признаков перед предсказанием

    Args:
        client (TestClient): Тестовый клиент API скоринга
    """
    payload = PAYLOAD | {"revolving_util": 0.9, "past_due_30_59": 1, "times_90_late": 2}
    client.post("/v1/score", json=payload)
    features = client.pred.call_args[0][0]
    assert features["income_per_dependent"] == 3500.0
    assert features["total_past_due"] == 3.0
    assert features["high_util_flag"] == 1.0
    assert "entity_id" not in features


def test_score_uses_online_store_when_entity_id_given(client: TestClient) -> None:
    """Функция проверки подстановки признаков из онлайн-хранилища по entity_id

    Args:
        client (TestClient): Тестовый клиент API скоринга
    """
    client.get_fs.return_value = {"age": 61, "monthly_income": 1234.0, "key_rate": 16.0}
    response = client.post("/v1/score", json=PAYLOAD | {"entity_id": 7})
    assert response.status_code == 200
    client.get_fs.assert_called_once_with(7)
    features = client.pred.call_args[0][0]
    assert features["age"] == 61.0
    assert features["monthly_income"] == 1234.0
    assert "key_rate" not in features


def test_score_online_store_miss_keeps_request_values(client: TestClient) -> None:
    """Функция проверки сохранения полей запроса при промахе онлайн-хранилища

    Args:
        client (TestClient): Тестовый клиент API скоринга
    """
    client.post("/v1/score", json=PAYLOAD | {"entity_id": 99})
    assert client.pred.call_args[0][0]["age"] == 40.0


def test_score_model_file_missing_503(client: TestClient) -> None:
    """Функция проверки ответа 503 при отсутствии файла модели

    Args:
        client (TestClient): Тестовый клиент API скоринга
    """
    client.pred.side_effect = FileNotFoundError
    response = client.post("/v1/score", json=PAYLOAD)
    assert response.status_code == 503
    assert response.json()["detail"] == "model unavailable"


def test_score_internal_error_500_hides_details(client: TestClient) -> None:
    """Функция проверки ответа 500 без текста внутренней ошибки

    Args:
        client (TestClient): Тестовый клиент API скоринга
    """
    client.pred.side_effect = RuntimeError("secret internal detail")
    response = client.post("/v1/score", json=PAYLOAD)
    assert response.status_code == 500
    assert response.json() == {"detail": "scoring failed"}


@pytest.mark.parametrize(
    "patch_",
    [
        {"age": 17},
        {"age": 101},
        {"revolving_util": -0.1},
        {"revolving_util": 10.1},
        {"monthly_income": -1},
        {"past_due_30_59": 21},
        {"num_dependents": -1},
        {"age": "abc"},
    ],
)
def test_score_rejects_out_of_range_values(client: TestClient, patch_: dict) -> None:
    """Функция проверки ответа 422 на значения вне допустимого диапазона

    Args:
        client (TestClient): Тестовый клиент API скоринга
        patch_ (dict): Подмена полей запроса
    """
    response = client.post("/v1/score", json=PAYLOAD | patch_)
    assert response.status_code == 422
    client.pred.assert_not_called()


def test_score_rejects_missing_required_field(client: TestClient) -> None:
    """Функция проверки ответа 422 при отсутствии обязательного поля

    Args:
        client (TestClient): Тестовый клиент API скоринга
    """
    payload = {k: v for k, v in PAYLOAD.items() if k != "monthly_income"}
    response = client.post("/v1/score", json=payload)
    assert response.status_code == 422
    assert any("monthly_income" in err["loc"] for err in response.json()["detail"])


def test_score_rejects_empty_body(client: TestClient) -> None:
    """Функция проверки ответа 422 на пустое тело запроса

    Args:
        client (TestClient): Тестовый клиент API скоринга
    """
    assert client.post("/v1/score", json={}).status_code == 422


def test_score_boundary_values_accepted(client: TestClient) -> None:
    """Функция проверки приёма граничных значений возраста, утилизации и дохода

    Args:
        client (TestClient): Тестовый клиент API скоринга
    """
    payload = PAYLOAD | {"age": 18, "revolving_util": 0, "monthly_income": 0, "num_dependents": 0}
    assert client.post("/v1/score", json=payload).status_code == 200


def test_lifespan_loads_model_and_survives_failure() -> None:
    """Функция проверки загрузки модели при старте и устойчивости к её отсутствию"""
    deps_mod._bundle = None
    with patch("api.deps.load_model_bundle", side_effect=FileNotFoundError):
        with TestClient(app) as c:  # старт не падает без модели
            assert c.get("/healthcheck").status_code == 200
    with patch("api.deps.load_model_bundle", return_value=BUNDLE) as load:
        with TestClient(app):
            load.assert_called_once()
    deps_mod._bundle = None


def test_get_bundle_is_cached() -> None:
    """Функция проверки кэширования бандла модели"""
    deps_mod._bundle = None
    loader = MagicMock(return_value=BUNDLE)
    with patch("api.deps.load_model_bundle", loader):
        assert deps_mod.get_bundle() is deps_mod.get_bundle()
    loader.assert_called_once()
    deps_mod._bundle = None


def test_score_online_null_field_keeps_request(client: TestClient) -> None:
    """Функция проверки сохранения поля запроса, если в кэше оно пустое

    Args:
        client (TestClient): Тестовый клиент API скоринга
    """
    client.get_fs.return_value = {"age": None, "monthly_income": 1000.0, "key_rate": 16.0}
    response = client.post("/v1/score", json=PAYLOAD | {"entity_id": 3})
    assert response.status_code == 200
    assert response.json()["features_source"] == "online"
    features = client.pred.call_args[0][0]
    assert features["age"] == 40.0
    assert features["monthly_income"] == 1000.0
    assert "key_rate" not in features
