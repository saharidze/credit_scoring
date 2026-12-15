"""Модуль проверки загрузки бандла модели и вероятности дефолта"""

from unittest.mock import MagicMock, patch

import joblib
import numpy as np
from sklearn.linear_model import LogisticRegression

from src.data.clean import FEATURE_COLUMNS
from src.models.train import load_model_bundle, predict_proba_one


def test_load_model_bundle_ok(tmp_path) -> None:
    """Функция проверки загрузки сохранённого бандла модели

    Args:
        tmp_path (pathlib.Path): Временный каталог pytest
    """
    path = tmp_path / "m.joblib"
    model = LogisticRegression().fit(
        np.zeros((4, len(FEATURE_COLUMNS))),
        [0, 1, 0, 1],
    )
    joblib.dump(
        {
            "model": model,
            "feature_columns": FEATURE_COLUMNS,
            "model_name": "x",
        },
        path,
    )
    bundle = load_model_bundle(path)
    assert bundle["model_name"] == "x"


def test_load_model_bundle_missing() -> None:
    """Функция проверки ошибки при отсутствии файла модели"""
    try:
        load_model_bundle(path=__import__("pathlib").Path("/tmp/no-such-model-xyz.joblib"))
        assert False
    except FileNotFoundError:
        pass


def test_predict_proba_one() -> None:
    """Функция проверки вероятности дефолта и времени инференса"""
    model = MagicMock()
    model.predict_proba.return_value = np.array([[0.2, 0.8]])
    bundle = {
        "model": model,
        "feature_columns": FEATURE_COLUMNS,
        "model_name": "mock",
    }
    features = {c: 1.0 for c in FEATURE_COLUMNS}
    with patch("src.models.train.load_model_bundle", return_value=bundle):
        proba, ms = predict_proba_one(features)
    assert 0 <= proba <= 1
    assert ms >= 0
