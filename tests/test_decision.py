"""Модуль проверки возрастных порогов, shadow A/B и двойного скора"""

# pylint: disable=protected-access

from unittest.mock import MagicMock, patch

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

import api.deps as deps_mod
from api.main import app
from src.models.decision import (
    AGE_LABELS,
    DEFAULT_THRESHOLD,
    FPR_GAP_TARGET,
    age_bucket,
    apply_thresholds,
    calibrate_age_thresholds,
    decide,
)
from src.models.train import build_postprocess, fairness_by_age
from tests.stubs import SCORE_PAYLOAD as PAYLOAD
from tests.stubs import FakeEngine

THRESHOLDS = {"18-29": 0.7, "30-44": 0.6, "45-59": 0.5, "60+": 0.3}


@pytest.mark.parametrize(
    "age,label",
    [
        (18, "18-29"),
        (29, "18-29"),
        (30, "30-44"),
        (44, "30-44"),
        (45, "45-59"),
        (59, "45-59"),
        (60, "60+"),
        (99, "60+"),
        (120, "60+"),
        (121, "60+"),
    ],
)
def test_age_bucket_boundaries(age: int, label: str) -> None:
    """Функция проверки границ возрастных бакетов

    Args:
        age (int): Возраст заёмщика
        label (str): Ожидаемая метка бакета
    """
    assert age_bucket(age) == label


def test_decide_uses_bucket_threshold_and_default() -> None:
    """Функция проверки порога бакета и порога по умолчанию в решении"""
    assert decide(0.65, 25, THRESHOLDS) == ("approve", 0.7)
    assert decide(0.7, 25, THRESHOLDS) == ("decline", 0.7)
    assert decide(0.35, 70, THRESHOLDS) == ("decline", 0.3)
    assert decide(0.5, 40, None) == ("decline", DEFAULT_THRESHOLD)
    assert decide(0.49, 40, {}) == ("approve", DEFAULT_THRESHOLD)


def _synthetic(n: int = 8000) -> tuple[pd.Series, pd.Series, pd.Series]:
    """Вспомогательная функция сборки синтетической вероятности, возраста и метки

    Args:
        n (int): Число наблюдений

    Returns:
        tuple[pd.Series, pd.Series, pd.Series]: Вероятность дефолта, возраст и метка
    """
    rng = np.random.default_rng(0)
    age = pd.Series(rng.integers(18, 90, n))
    y = pd.Series((rng.random(n) < 0.1).astype(int))
    shift = (90 - age) / 90  # молодые получают завышенный риск
    proba = pd.Series(np.clip(0.2 * y + 1.0 * shift * rng.random(n) + 0.1 * rng.random(n), 0, 1))
    return proba, age, y


def test_calibrate_reduces_fpr_gap() -> None:
    """Функция проверки снижения разрыва FPR после калибровки порогов"""
    proba, age, y = _synthetic()
    before = fairness_by_age(age, y, apply_thresholds(proba, age, None))["max_fpr_gap"]
    thresholds = calibrate_age_thresholds(proba, age, y)
    after = fairness_by_age(age, y, apply_thresholds(proba, age, thresholds))["max_fpr_gap"]
    assert set(thresholds) == set(AGE_LABELS)
    assert after < before
    assert after < FPR_GAP_TARGET


def test_calibrate_empty_bucket_falls_back_to_default() -> None:
    """Функция проверки порога по умолчанию для пустого возрастного бакета"""
    proba, age, y = pd.Series([0.1, 0.9]), pd.Series([25, 26]), pd.Series([0, 1])
    assert calibrate_age_thresholds(proba, age, y)["60+"] == DEFAULT_THRESHOLD


def test_apply_thresholds_matches_decide() -> None:
    """Функция проверки совпадения apply_thresholds с решением decide"""
    proba = pd.Series([0.65, 0.7, 0.35, 0.5], index=[10, 11, 12, 13])
    age = pd.Series([25, 25, 70, 40], index=proba.index)
    pred = apply_thresholds(proba, age, THRESHOLDS)
    expected = [decide(p, a, THRESHOLDS)[0] == "decline" for p, a in zip(proba, age)]
    assert pred.tolist() == [int(v) for v in expected]
    assert list(pred.index) == [10, 11, 12, 13]


def test_build_postprocess_shadow_ab_block() -> None:
    """Функция проверки блока shadow A/B и калиброванной справедливости"""
    proba, age, y = _synthetic()
    x = pd.DataFrame({"age": age})
    model = MagicMock()
    model.predict_proba.side_effect = lambda frame: np.column_stack(
        [1 - proba[frame.index], proba[frame.index]]
    )
    control = MagicMock()
    control.predict_proba.side_effect = lambda frame: np.column_stack(
        [1 - (proba[frame.index] * 0.5), proba[frame.index] * 0.5]
    )
    with patch("src.models.train.hypothesis_tests", return_value={}):
        post = build_postprocess(model, control, x, x, y, y)
    ab = post["shadow_ab"]
    assert ab["gain"] == pytest.approx(ab["auc_challenger"] - ab["auc_control"])
    assert 0.0 <= ab["agreement"] <= 1.0
    assert post["fairness_calibrated"]["max_fpr_gap"] < FPR_GAP_TARGET
    assert post["age_thresholds"] == post["fairness_calibrated"]["age_thresholds"]


@pytest.fixture(name="client")
def fixture_client():
    """Функция подготовки клиента API с возрастными порогами и контрольной моделью

    Returns:
        TestClient: Клиент для проверки двойного скора
    """
    bundle = {
        "model": object(),
        "feature_columns": [],
        "model_name": "challenger",
        "age_thresholds": THRESHOLDS,
        "control_model": object(),
        "control_model_name": "logreg",
    }
    deps_mod._bundle = bundle
    with (
        patch("api.deps.get_engine", return_value=FakeEngine()),
        patch("api.deps.online_fs.get_features", return_value=None),
        patch("api.deps.predict_proba_one", side_effect=[(0.55, 1.0), (0.45, 1.0)]),
    ):
        yield TestClient(app)
    deps_mod._bundle = None


def test_score_uses_age_threshold_and_dual_score(client: TestClient) -> None:
    """Функция проверки возрастного порога и теневого решения в ответе скоринга

    Args:
        client (TestClient): Тестовый клиент API скоринга
    """
    body = client.post("/v1/score", json=PAYLOAD | {"age": 25}).json()
    assert body["threshold"] == 0.7
    assert body["decision"] == "approve"
    assert body["shadow_probability"] == 0.45
    assert body["shadow_decision"] == "approve"


def test_score_without_control_has_no_shadow() -> None:
    """Функция проверки отсутствия теневого скора без контрольной модели"""
    deps_mod._bundle = {"model": object(), "feature_columns": [], "model_name": "m"}
    try:
        with patch("api.deps.predict_proba_one", return_value=(0.5, 1.0)):
            body = TestClient(app).post("/v1/score", json=PAYLOAD).json()
    finally:
        deps_mod._bundle = None
    assert (body["threshold"], body["decision"]) == (DEFAULT_THRESHOLD, "decline")
    assert body["shadow_probability"] is None
    assert body["shadow_decision"] is None


@pytest.mark.parametrize(
    "age,threshold",
    [(29, 0.7), (30, 0.6), (45, 0.5), (60, 0.3)],
)
def test_decide_equal_to_bucket_threshold_declines(age: int, threshold: float) -> None:
    """Функция проверки отказа при вероятности, равной порогу бакета

    Args:
        age (int): Возраст на границе бакета
        threshold (float): Порог этого бакета
    """
    assert decide(threshold, age, THRESHOLDS) == ("decline", threshold)
    assert decide(threshold - 0.01, age, THRESHOLDS) == ("approve", threshold)


def test_decide_missing_bucket_key_uses_default() -> None:
    """Функция проверки порога по умолчанию, если в словаре нет бакета"""
    assert decide(0.5, 70, {"18-29": 0.9}) == ("decline", DEFAULT_THRESHOLD)
    assert decide(0.49, 70, {"18-29": 0.9}) == ("approve", DEFAULT_THRESHOLD)


def test_calibrate_known_quantile_and_empty_groups() -> None:
    """Функция проверки квантиля порога и пустых возрастных групп"""
    proba = pd.Series([0.1, 0.4, 0.2, 0.9, 0.3])
    age = pd.Series([25, 29, 35, 70, 50])
    y_true = pd.Series([0, 0, 1, 1, 0])
    got = calibrate_age_thresholds(proba, age, y_true, target_fpr=0.5)
    assert got["18-29"] == pytest.approx(0.25)
    assert got["30-44"] == DEFAULT_THRESHOLD
    assert got["45-59"] == pytest.approx(0.3)
    assert got["60+"] == DEFAULT_THRESHOLD


def test_calibrate_empty_input_uses_default() -> None:
    """Функция проверки порогов по умолчанию на пустых сериях"""
    with pytest.warns(RuntimeWarning):
        got = calibrate_age_thresholds(
            pd.Series(dtype=float),
            pd.Series(dtype=float),
            pd.Series(dtype=int),
        )
    assert got == {label: DEFAULT_THRESHOLD for label in AGE_LABELS}


def test_apply_thresholds_equality_uses_default_when_missing() -> None:
    """Функция проверки включения равенства порогу и порога по умолчанию"""
    pred = apply_thresholds(pd.Series([0.5, 0.49]), pd.Series([40, 40]), None)
    assert pred.tolist() == [1, 0]


def test_fairness_without_negatives_is_zero_gap() -> None:
    """Функция проверки нулевого разрыва FPR без негативных меток"""
    result = fairness_by_age(pd.Series([22, 80]), pd.Series([1, 1]), pd.Series([0, 1]))
    assert result == {"max_fpr_gap": 0.0, "fpr_by_age": {}}


def test_score_age_thresholds_without_control_model() -> None:
    """Функция проверки возрастного порога без контрольной модели"""
    deps_mod._bundle = {
        "model": object(),
        "feature_columns": [],
        "model_name": "m",
        "age_thresholds": THRESHOLDS,
    }
    try:
        with patch("api.deps.predict_proba_one", return_value=(0.7, 1.0)):
            body = TestClient(app).post("/v1/score", json=PAYLOAD | {"age": 25}).json()
    finally:
        deps_mod._bundle = None
    assert (body["decision"], body["threshold"]) == ("decline", 0.7)
    assert body["shadow_probability"] is None
    assert body["shadow_decision"] is None


def test_score_empty_thresholds_use_default_half() -> None:
    """Функция проверки решения по порогу 0.5 при пустом словаре порогов"""
    deps_mod._bundle = {
        "model": object(),
        "feature_columns": [],
        "model_name": "m",
        "age_thresholds": {},
    }
    try:
        with patch("api.deps.predict_proba_one", return_value=(0.5, 1.0)):
            body = TestClient(app).post("/v1/score", json=PAYLOAD | {"age": 25}).json()
    finally:
        deps_mod._bundle = None
    assert (body["decision"], body["threshold"]) == ("decline", DEFAULT_THRESHOLD)
    assert body["shadow_probability"] is None
    assert body["shadow_decision"] is None


def test_score_shadow_half_declines_while_age_threshold_approves() -> None:
    """Функция проверки теневого отказа на 0.5 при одобрении по порогу бакета"""
    deps_mod._bundle = {
        "model": object(),
        "feature_columns": [],
        "model_name": "challenger",
        "age_thresholds": THRESHOLDS,
        "control_model": object(),
        "control_model_name": "logreg",
    }
    try:
        with patch("api.deps.predict_proba_one", side_effect=[(0.65, 1.0), (0.5, 1.0)]):
            body = TestClient(app).post("/v1/score", json=PAYLOAD | {"age": 25}).json()
    finally:
        deps_mod._bundle = None
    assert (body["decision"], body["threshold"]) == ("approve", 0.7)
    assert body["shadow_probability"] == 0.5
    assert body["shadow_decision"] == "decline"


def test_score_control_model_error_hides_details() -> None:
    """Функция проверки ответа основной модели при ошибке контрольной"""
    deps_mod._bundle = {
        "model": object(),
        "feature_columns": [],
        "model_name": "m",
        "age_thresholds": THRESHOLDS,
        "control_model": object(),
    }
    try:
        with patch(
            "api.deps.predict_proba_one",
            side_effect=[(0.2, 1.0), RuntimeError("secret control failure")],
        ):
            response = TestClient(app).post("/v1/score", json=PAYLOAD)
    finally:
        deps_mod._bundle = None
    assert response.status_code == 200
    body = response.json()
    assert body["decision"] == "approve"
    assert body["threshold"] == THRESHOLDS["30-44"]
    assert body["shadow_probability"] is None
    assert body["shadow_decision"] is None
    assert "secret" not in response.text
