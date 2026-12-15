"""Модуль проверки обучения и выбора модели на синтетике"""

import json

import joblib
import numpy as np
import pandas as pd
import pytest
from sklearn.linear_model import LogisticRegression

from src.data.clean import FEATURE_COLUMNS
from src.models.decision import AGE_LABELS
from src.models.train import (
    _fpr_independence_p,
    bootstrap_auc_gain,
    hypothesis_tests,
    postprocess_existing,
    ranking_metrics,
    train_and_select,
)
from src.utils.config import PROJECT_ROOT


def test_train_and_select_on_sample(monkeypatch, tmp_path) -> None:
    """Функция проверки обучения и выбора модели на синтетической выборке

    Args:
        monkeypatch (pytest.MonkeyPatch): Подмена загрузки данных и путей артефактов
        tmp_path (pathlib.Path): Временный каталог pytest
    """
    sample = PROJECT_ROOT / "data" / "samples" / "cs-training-sample.csv"
    if sample.exists():
        frame = pd.read_csv(sample)
    else:
        frame = pd.DataFrame(
            {
                "id": list(range(100)),
                "serious_dlqin2yrs": [i % 5 == 0 for i in range(100)],
                "revolving_utilization_of_unsecured_lines": [0.1 + (i % 10) / 10 for i in range(100)],
                "age": [25 + (i % 40) for i in range(100)],
                "number_of_time_30_59_days_past_due_not_worse": [i % 3 for i in range(100)],
                "debt_ratio": [0.1 + (i % 7) / 10 for i in range(100)],
                "monthly_income": [3000 + 10 * i for i in range(100)],
                "number_of_open_credit_lines_and_loans": [1 + i % 8 for i in range(100)],
                "number_of_times_90_days_late": [i % 2 for i in range(100)],
                "number_real_estate_loans_or_lines": [i % 3 for i in range(100)],
                "number_of_time_60_89_days_past_due_not_worse": [0 for _ in range(100)],
                "number_of_dependents": [i % 4 for i in range(100)],
            }
        )

    def fake_load(path=None):
        return frame

    model_path = tmp_path / "model.joblib"
    prep_path = tmp_path / "prep.joblib"
    metrics_path = tmp_path / "metrics.json"

    def _settings():
        return type(
            "S",
            (),
            {
                "model_file": model_path,
                "preprocessor_file": prep_path,
            },
        )()

    monkeypatch.setattr("src.models.train.load_raw_frame", fake_load)
    monkeypatch.setattr("src.models.train.get_settings", _settings)
    monkeypatch.setattr("src.models.train.METRICS_PATH", metrics_path)

    summary = train_and_select(limit=None, include_svm=False)
    assert summary["best_auc"] >= 0.5
    assert model_path.exists()
    bundle = joblib.load(model_path)
    assert set(bundle["feature_columns"]) == set(FEATURE_COLUMNS)
    assert set(bundle["age_thresholds"]) == set(AGE_LABELS)
    assert bundle["control_model_name"] == "logreg"
    assert "control_model" in bundle
    calibrated = summary["results"][summary["best_model"]]["fairness_calibrated"]
    assert calibrated["age_thresholds"] == summary["age_thresholds"] == bundle["age_thresholds"]
    assert summary["shadow_ab"]["control"] == "logreg"
    assert summary["shadow_ab"]["n_holdout"] == summary["n_test"]
    assert summary["shadow_ab"]["gain"] == pytest.approx(
        summary["shadow_ab"]["auc_challenger"] - summary["shadow_ab"]["auc_control"]
    )


def _holdout_frame(n: int = 50) -> tuple[pd.DataFrame, pd.Series]:
    """Вспомогательная функция сборки маленькой матрицы признаков и меток

    Args:
        n (int): Число строк

    Returns:
        tuple[pd.DataFrame, pd.Series]: Признаки и метки дефолта
    """
    rows = []
    for i in range(n):
        row = {col: float((i + len(col)) % 5) for col in FEATURE_COLUMNS}
        row["age"] = float(18 + (i % 70))
        rows.append(row)
    y = pd.Series([1 if i % 5 == 0 else 0 for i in range(n)])
    return pd.DataFrame(rows), y


def test_postprocess_existing_writes_thresholds_and_shadow(monkeypatch, tmp_path) -> None:
    """Функция проверки записи age-порогов и shadow A/B без повторного HPO

    Args:
        monkeypatch (pytest.MonkeyPatch): Подмена загрузки признаков и пути метрик
        tmp_path (pathlib.Path): Временный каталог pytest
    """
    x, y = _holdout_frame()
    model = LogisticRegression(max_iter=200).fit(x, y)
    model_path = tmp_path / "model.joblib"
    joblib.dump(
        {"model": model, "feature_columns": FEATURE_COLUMNS, "model_name": "hist_gbm"},
        model_path,
    )
    metrics_path = tmp_path / "metrics.json"
    metrics_path.write_text(json.dumps({"results": {"hist_gbm": {}}}), encoding="utf-8")

    def _prepare_xy(limit=None):
        return x, y

    monkeypatch.setattr("src.models.train.prepare_xy", _prepare_xy)
    monkeypatch.setattr("src.models.train.METRICS_PATH", metrics_path)

    metrics = postprocess_existing(model_path)

    assert set(metrics["age_thresholds"]) == set(AGE_LABELS)
    assert metrics["shadow_ab"]["control"] == "logreg"
    assert metrics["shadow_ab"]["n_holdout"] == 10
    assert "fairness_calibrated" in metrics["results"]["hist_gbm"]
    bundle = joblib.load(model_path)
    assert bundle["control_model_name"] == "logreg"
    assert set(bundle["age_thresholds"]) == set(AGE_LABELS)


def test_postprocess_existing_missing_model_raises(tmp_path) -> None:
    """Функция проверки ошибки при отсутствии файла модели

    Args:
        tmp_path (pathlib.Path): Временный каталог pytest
    """
    with pytest.raises(FileNotFoundError):
        postprocess_existing(tmp_path / "missing.joblib")


def test_postprocess_existing_missing_metrics_raises(monkeypatch, tmp_path) -> None:
    """Функция проверки ошибки при отсутствии metrics.json

    Args:
        monkeypatch (pytest.MonkeyPatch): Подмена загрузки признаков и пути метрик
        tmp_path (pathlib.Path): Временный каталог pytest
    """
    x, y = _holdout_frame()
    model = LogisticRegression(max_iter=200).fit(x, y)
    model_path = tmp_path / "model.joblib"
    joblib.dump(
        {"model": model, "feature_columns": FEATURE_COLUMNS, "model_name": "hist_gbm"},
        model_path,
    )

    def _prepare_xy(limit=None):
        return x, y

    monkeypatch.setattr("src.models.train.prepare_xy", _prepare_xy)
    monkeypatch.setattr("src.models.train.METRICS_PATH", tmp_path / "missing-metrics.json")
    before = model_path.read_bytes()
    with pytest.raises(FileNotFoundError):
        postprocess_existing(model_path)
    assert model_path.read_bytes() == before


def test_bootstrap_auc_gain_better_model_excludes_zero() -> None:
    """Функция проверки, что интервал разницы AUC явно лучшей модели не содержит ноль"""
    rng = np.random.default_rng(0)
    y = pd.Series(rng.integers(0, 2, 500))
    signal = y.to_numpy() + rng.normal(0, 0.5, 500)

    low, high = bootstrap_auc_gain(y, signal, rng.normal(size=500), rounds=200)

    assert 0 < low < high


def test_bootstrap_auc_gain_same_model_is_zero() -> None:
    """Функция проверки нулевого интервала, если модели совпадают"""
    rng = np.random.default_rng(1)
    y = pd.Series(rng.integers(0, 2, 200))
    proba = rng.random(200)

    assert bootstrap_auc_gain(y, proba, proba, rounds=50) == (0.0, 0.0)


def test_ranking_metrics_perfect_and_random() -> None:
    """Функция проверки Gini и KS на идеальном и обратном ранжировании"""
    y = pd.Series([0, 0, 1, 1])

    assert ranking_metrics(y, pd.Series([0.1, 0.2, 0.8, 0.9])) == {"gini": 1.0, "ks": 1.0}
    assert ranking_metrics(y, pd.Series([0.9, 0.8, 0.2, 0.1]))["gini"] == -1.0


class _PastDueModel:
    """Модель, риск которой зависит только от просрочек"""

    def predict_proba(self, frame: pd.DataFrame) -> np.ndarray:
        """
        Метод расчёта вероятностей классов

        Args:
            frame (pd.DataFrame): Признаки модели

        Returns:
            np.ndarray: Вероятности классов 0 и 1
        """
        proba = 1 / (1 + np.exp(3 - 1.5 * frame["total_past_due"].to_numpy()))
        return np.column_stack([1 - proba, proba])


def test_hypothesis_tests_confirms_all_on_synthetic_data() -> None:
    """Функция проверки H1-H3 на данных, где риск задают просрочки, а решения не зависят от возраста"""
    rng = np.random.default_rng(3)
    n = 2000
    x = pd.DataFrame(rng.random((n, len(FEATURE_COLUMNS))), columns=FEATURE_COLUMNS)
    x["age"] = rng.integers(18, 90, n)
    x["total_past_due"] = rng.poisson(0.8, n)
    model = _PastDueModel()
    proba = pd.Series(model.predict_proba(x)[:, 1])
    y = pd.Series((rng.random(n) < proba).astype(int))
    control = proba.to_numpy() + rng.normal(0, 0.3, n)
    fair = pd.Series((rng.random(n) < 0.2).astype(int))

    result = hypothesis_tests(model, x, y, proba, control, fair, rounds=100)

    assert result["alpha"] == 0.05
    assert result["h1"]["auc_drop_behaviour"] > result["h1"]["auc_drop_demographic"]
    assert result["h1"]["p_value"] < 0.05 and result["h1"]["confirmed"]
    assert 0 < result["h2"]["ci_low"] < result["h2"]["ci_high"]
    assert result["h2"]["p_value"] < 0.05 and result["h2"]["confirmed"]
    assert result["h3"]["p_value_age_thresholds"] > 0.05
    assert result["h3"]["fpr_gap_upper_95"] < 0.15 and result["h3"]["confirmed"]


def test_fpr_independence_p_detects_age_gap() -> None:
    """Функция проверки, что хи-квадрат видит разницу ложных отказов по возрасту и не видит при равных"""
    ages = pd.Series([25] * 200 + [70] * 200)
    y = pd.Series([0] * 400)
    unfair = pd.Series([1] * 100 + [0] * 100 + [1] * 10 + [0] * 190)
    equal = pd.Series(([1] * 40 + [0] * 160) * 2)

    assert _fpr_independence_p(ages, y, unfair) < 0.05
    assert _fpr_independence_p(ages, y, equal) == pytest.approx(1.0)
