"""Модуль проверки подсказок для одобрения заявки и страницы формы"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from src.data.clean import FEATURE_COLUMNS
from src.models.hints import COMBINED_HINT, TYPICAL_BORROWER, WHAT_IF_GRIDS, build_explanation, build_hints
from tests.stubs import SCORE_PAYLOAD

RISKY = SCORE_PAYLOAD | {"revolving_util": 0.9, "debt_ratio": 0.8, "age": 40}
BUNDLE = {"model": object(), "model_name": "fake", "age_thresholds": {"30-44": 0.5}}


def _fake_predict(features: dict, bundle: dict) -> tuple[float, float]:
    """
    Вспомогательная функция риска, растущего с загрузкой лимитов и долговой нагрузкой

    Args:
        features (dict): Признаки модели
        bundle (dict): Бандл модели

    Returns:
        tuple[float, float]: Вероятность дефолта и задержка
    """
    assert bundle is BUNDLE
    return 0.4 * features["revolving_util"] + 0.3 * features["debt_ratio"], 1.0


def test_build_hints_only_improving_changes() -> None:
    """Функция проверки, что в подсказки попадают только изменения, снижающие риск"""
    base, hints = build_hints(RISKY, BUNDLE, _fake_predict)

    assert base > 0.5
    features = {hint["feature"] for hint in hints}
    assert features == {"revolving_util", "debt_ratio", None}
    assert not features & {"age", "num_dependents"}
    probabilities = [hint["default_probability"] for hint in hints]
    assert probabilities == sorted(probabilities)
    assert all(proba < base for proba in probabilities)


def test_build_hints_combined_flips_decision() -> None:
    """Функция проверки, что все изменения вместе дают одобрение"""
    _, hints = build_hints(RISKY, BUNDLE, _fake_predict)

    combined = next(hint for hint in hints if hint["label"] == COMBINED_HINT)
    assert combined["default_probability"] < 0.5
    assert combined["decision"] == "approve"
    assert hints[0] is combined


def test_build_hints_nothing_to_improve() -> None:
    """Функция проверки пустых подсказок, если параметры уже в норме"""
    payload = SCORE_PAYLOAD | {"revolving_util": 0.1, "debt_ratio": 0.2}
    base, hints = build_hints(payload, BUNDLE, _fake_predict)

    assert base < 0.5
    assert not hints


def test_hints_endpoint(client: TestClient, score_payload: dict) -> None:
    """Функция проверки контракта роута подсказок при постоянном риске модели

    Args:
        client (TestClient): Тестовый клиент API скоринга
        score_payload (dict): Валидный запрос скоринга
    """
    response = client.post("/v1/hints", json=score_payload)

    assert response.status_code == 200
    assert response.json() == {
        "default_probability": 0.1,
        "decision": "approve",
        "threshold": 0.5,
        "hints": [],
    }


def test_hints_endpoint_validation_error(client: TestClient) -> None:
    """Функция проверки ответа 422 на неполный запрос подсказок

    Args:
        client (TestClient): Тестовый клиент API скоринга
    """
    assert client.post("/v1/hints", json={"age": 10}).status_code == 422


def test_ui_page(client: TestClient) -> None:
    """Функция проверки отдачи страницы формы скоринга

    Args:
        client (TestClient): Тестовый клиент API скоринга
    """
    response = client.get("/")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "/v1/score" in response.text
    assert "/v1/hints" in response.text
    assert "/v1/explain" in response.text


class _LinearModel:
    """Модель риска, растущего с загрузкой лимитов и долговой нагрузкой"""

    def predict_proba(self, frame: pd.DataFrame) -> np.ndarray:
        """
        Метод расчёта вероятностей классов

        Args:
            frame (pd.DataFrame): Признаки модели

        Returns:
            np.ndarray: Вероятности классов 0 и 1
        """
        proba = (0.4 * frame["revolving_util"] + 0.3 * frame["debt_ratio"]).to_numpy()
        return np.column_stack([1 - proba, proba])


EXPLAIN_BUNDLE = {"model": _LinearModel(), "feature_columns": FEATURE_COLUMNS}


def test_build_explanation_contributions() -> None:
    """Функция проверки вкладов только отличных от типичных параметров по убыванию модуля"""
    result = build_explanation(RISKY, EXPLAIN_BUNDLE)

    assert result["default_probability"] == pytest.approx(0.4 * 0.9 + 0.3 * 0.8)
    deltas = {item["feature"]: item["delta"] for item in result["contributions"]}
    assert set(deltas) == {name for name, value in TYPICAL_BORROWER.items() if RISKY[name] != value}
    assert deltas["revolving_util"] == pytest.approx(0.4 * (0.9 - 0.15))
    assert deltas["debt_ratio"] == pytest.approx(0.3 * (0.8 - 0.37))
    assert deltas["age"] == pytest.approx(0)
    modules = [abs(item["delta"]) for item in result["contributions"]]
    assert modules == sorted(modules, reverse=True)


def test_build_explanation_curves() -> None:
    """Функция проверки кривых риска: текущее значение на кривой, значения по возрастанию"""
    payload = RISKY | {"monthly_income": 50000}
    curves = {curve["feature"]: curve for curve in build_explanation(payload, EXPLAIN_BUNDLE)["curves"]}

    assert set(curves) == set(WHAT_IF_GRIDS)
    for name, curve in curves.items():
        values = [point["value"] for point in curve["points"]]
        assert values == sorted(values)
        assert payload[name] in values
    util = [point["default_probability"] for point in curves["revolving_util"]["points"]]
    assert util == sorted(util)
    assert curves["monthly_income"]["points"][-1]["value"] == 50000


def test_explain_endpoint(client: TestClient, monkeypatch) -> None:
    """Функция проверки контракта роута объяснения оценки

    Args:
        client (TestClient): Тестовый клиент API скоринга
        monkeypatch (pytest.MonkeyPatch): Подмена бандла модели
    """
    monkeypatch.setattr("api.deps._bundle", EXPLAIN_BUNDLE)

    response = client.post("/v1/explain", json=RISKY)

    assert response.status_code == 200
    body = response.json()
    assert body["default_probability"] == pytest.approx(0.6)
    assert body["contributions"][0]["feature"] == "revolving_util"
    assert [curve["feature"] for curve in body["curves"]] == list(WHAT_IF_GRIDS)


def test_explain_endpoint_model_failure(client: TestClient, score_payload: dict) -> None:
    """Функция проверки ответа 500 без текста исключения, если модель упала

    Args:
        client (TestClient): Тестовый клиент API скоринга
        score_payload (dict): Валидный запрос скоринга
    """
    response = client.post("/v1/explain", json=score_payload)

    assert response.status_code == 500
    assert response.json() == {"detail": "explain failed"}
