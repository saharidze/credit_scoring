"""Модуль проверки артефакта модели, AUC и латентности инференса"""

import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pytest
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

from src.data.clean import FEATURE_COLUMNS, TARGET_COLUMN
from src.models.train import load_model_bundle, predict_proba_one

PROCESSED = Path(__file__).resolve().parents[1] / "data" / "processed"
MODEL_PATH = PROCESSED / "model.joblib"
METRICS_PATH = PROCESSED / "metrics.json"
FEATURES_PATH = PROCESSED / "features.parquet"
MIN_AUC = 0.8
MAX_LATENCY_MS = 200

needs_model = pytest.mark.skipif(not MODEL_PATH.exists(), reason="model.joblib отсутствует")


@needs_model
def test_real_model_bundle_loads_with_required_keys() -> None:
    """Функция проверки ключей загруженного бандла модели"""
    bundle = load_model_bundle(MODEL_PATH)
    assert bundle["feature_columns"] == FEATURE_COLUMNS
    assert hasattr(bundle["model"], "predict_proba")
    assert bundle["model_name"]


@needs_model
def test_real_model_predict_proba_one_in_range_and_fast(monkeypatch) -> None:
    """Функция проверки диапазона и скорости вероятности реальной модели

    Args:
        monkeypatch (pytest.MonkeyPatch): Подмена загрузки бандла модели
    """
    bundle = load_model_bundle(MODEL_PATH)
    monkeypatch.setattr("src.models.train.load_model_bundle", lambda: bundle)
    low_risk = {c: 0.0 for c in FEATURE_COLUMNS} | {"age": 50, "monthly_income": 9000}
    high_risk = low_risk | {
        "revolving_util": 5.0,
        "past_due_30_59": 5,
        "times_90_late": 5,
        "past_due_60_89": 5,
        "total_past_due": 15,
        "high_util_flag": 1,
    }
    p_low, ms_low = predict_proba_one(low_risk)
    p_high, ms_high = predict_proba_one(high_risk)
    assert 0.0 <= p_low <= 1.0
    assert 0.0 <= p_high <= 1.0
    assert p_high > p_low
    assert ms_low < MAX_LATENCY_MS
    assert ms_high < MAX_LATENCY_MS


@pytest.mark.skipif(not METRICS_PATH.exists(), reason="metrics.json отсутствует")
def test_recorded_best_auc_above_threshold() -> None:
    """Функция проверки записанного AUC выше порога"""
    metrics = json.loads(METRICS_PATH.read_text(encoding="utf-8"))
    assert metrics["best_auc"] >= MIN_AUC
    assert metrics["best_auc"] == max(
        m["auc_roc"] for m in metrics["results"].values() if isinstance(m, dict)
    )


@needs_model
@pytest.mark.skipif(not FEATURES_PATH.exists(), reason="features.parquet отсутствует")
def test_real_model_auc_on_features_sample() -> None:
    """Функция проверки AUC реальной модели на выборке признаков"""
    bundle = load_model_bundle(MODEL_PATH)
    full = pd.read_parquet(FEATURES_PATH)
    frame = full.sample(n=min(20000, len(full)), random_state=0)
    proba = bundle["model"].predict_proba(frame[FEATURE_COLUMNS])[:, 1]
    assert roc_auc_score(frame[TARGET_COLUMN], proba) >= MIN_AUC


def test_predict_proba_one_real_estimator_latency(monkeypatch) -> None:
    """Функция проверки латентности инференса линейной модели

    Args:
        monkeypatch (pytest.MonkeyPatch): Подмена загрузки бандла модели
    """
    rng = np.random.default_rng(0)
    x = rng.normal(size=(500, len(FEATURE_COLUMNS)))
    y = (x[:, 0] > 0).astype(int)
    model = LogisticRegression(max_iter=300).fit(pd.DataFrame(x, columns=FEATURE_COLUMNS), y)
    bundle = {"model": model, "feature_columns": FEATURE_COLUMNS, "model_name": "lr"}
    monkeypatch.setattr("src.models.train.load_model_bundle", lambda: bundle)
    proba, latency_ms = predict_proba_one({c: 1.0 for c in FEATURE_COLUMNS})
    assert 0.5 < proba <= 1.0
    assert 0 <= latency_ms < MAX_LATENCY_MS


def test_predict_proba_one_missing_feature_raises(monkeypatch) -> None:
    """Функция проверки ошибки при отсутствии признака

    Args:
        monkeypatch (pytest.MonkeyPatch): Подмена загрузки бандла модели
    """
    bundle = {"model": object(), "feature_columns": FEATURE_COLUMNS, "model_name": "x"}
    monkeypatch.setattr("src.models.train.load_model_bundle", lambda: bundle)
    with pytest.raises(KeyError):
        predict_proba_one({"age": 30.0})


def test_load_model_bundle_missing_keys_raises(tmp_path) -> None:
    """Функция проверки ошибки бандла без обязательных ключей

    Args:
        tmp_path (Path): Временный каталог pytest
    """
    path = tmp_path / "bad.joblib"
    joblib.dump({"model": object()}, path)
    with pytest.raises(ValueError, match="missing keys"):
        load_model_bundle(path)
