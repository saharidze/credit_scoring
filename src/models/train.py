"""Модуль обучения и сравнения моделей кредитного скоринга"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from scipy.stats import chi2_contingency
from sklearn.ensemble import (
    HistGradientBoostingClassifier,
    RandomForestClassifier,
)
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)
from sklearn.model_selection import RandomizedSearchCV, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

from src.data.clean import FEATURE_COLUMNS, TARGET_COLUMN, build_features
from src.data.download import load_raw_frame
from src.models.decision import (
    AGE_BINS,
    AGE_LABELS,
    DEFAULT_THRESHOLD,
    FPR_GAP_TARGET,
    apply_thresholds,
    calibrate_age_thresholds,
)
from src.utils.config import PROJECT_ROOT, get_settings

METRICS_PATH = PROJECT_ROOT / "data" / "processed" / "metrics.json"
BOOTSTRAP_ROUNDS = 1000
ALPHA = 0.05
BEHAVIOUR_FEATURES = [
    "revolving_util",
    "high_util_flag",
    "past_due_30_59",
    "times_90_late",
    "past_due_60_89",
    "total_past_due",
]
DEMOGRAPHIC_FEATURES = ["age", "num_dependents"]


def prepare_xy(limit: int | None = None) -> tuple[pd.DataFrame, pd.Series]:
    """
    Функция подготовки матрицы признаков и целевой переменной из сырого CSV

    Args:
        limit (int | None): Максимум строк; None — все строки

    Returns:
        tuple[pd.DataFrame, pd.Series]: Признаки и целевая переменная
    """
    frame = load_raw_frame()
    if limit is not None:
        frame = frame.head(limit)

    features = build_features(frame)

    return features[FEATURE_COLUMNS], features[TARGET_COLUMN]


def _metrics(y_true, y_prob, y_pred) -> dict[str, float]:
    """
    Вспомогательная функция расчёта метрик классификации

    Args:
        y_true: Истинные метки
        y_prob: Вероятности положительного класса
        y_pred: Предсказанные метки

    Returns:
        dict[str, float]: Метрики auc_roc, precision, recall, f1 и accuracy
    """
    return {
        "auc_roc": float(roc_auc_score(y_true, y_prob)),
        "precision": float(precision_score(y_true, y_pred, zero_division=0)),
        "recall": float(recall_score(y_true, y_pred, zero_division=0)),
        "f1": float(f1_score(y_true, y_pred, zero_division=0)),
        "accuracy": float(accuracy_score(y_true, y_pred)),
    }


def fairness_by_age(ages: pd.Series, y_true: pd.Series, y_pred: pd.Series) -> dict[str, Any]:
    """
    Функция оценки разброса FPR по возрастным бакетам

    Args:
        ages (pd.Series): Возраст клиентов
        y_true (pd.Series): Истинные метки
        y_pred (pd.Series): Предсказанные метки

    Returns:
        dict[str, Any]: Максимальный разрыв FPR и FPR по бакетам
    """
    buckets = pd.cut(
        ages,
        bins=AGE_BINS,
        right=False,
        labels=AGE_LABELS,
    )
    fprs: dict[str, float] = {}
    for name in AGE_LABELS:
        mask = buckets == name
        if mask.sum() == 0:
            continue

        yt = y_true[mask]
        yp = y_pred[mask]
        negatives = yt == 0
        if negatives.sum() == 0:
            continue

        fprs[name] = float(((yp[negatives] == 1).sum()) / negatives.sum())

    if not fprs:
        return {"max_fpr_gap": 0.0, "fpr_by_age": {}}

    values = list(fprs.values())

    return {"max_fpr_gap": float(max(values) - min(values)), "fpr_by_age": fprs}


def build_candidates(include_svm: bool = True) -> dict[str, Any]:
    """
    Функция сборки словаря кандидатных моделей

    Args:
        include_svm (bool): Включить SVM в набор

    Returns:
        dict[str, Any]: Имя модели и оценщик
    """
    candidates: dict[str, Any] = {
        "logreg": Pipeline(
            [
                ("scaler", StandardScaler()),
                (
                    "clf",
                    LogisticRegression(
                        max_iter=1000,
                        class_weight="balanced",
                        random_state=42,
                    ),
                ),
            ]
        ),
        "random_forest": RandomForestClassifier(
            n_estimators=200,
            max_depth=12,
            class_weight="balanced",
            random_state=42,
            n_jobs=-1,
        ),
        "hist_gbm": HistGradientBoostingClassifier(
            max_depth=8,
            learning_rate=0.05,
            max_iter=300,
            random_state=42,
            class_weight="balanced",
        ),
    }
    if include_svm:
        candidates["svm"] = Pipeline(
            [
                ("scaler", StandardScaler()),
                (
                    "clf",
                    SVC(
                        kernel="rbf",
                        probability=True,
                        class_weight="balanced",
                        random_state=42,
                    ),
                ),
            ]
        )

    return candidates


def tune_hist_gbm(x_train, y_train) -> HistGradientBoostingClassifier:
    """
    Функция подбора гиперпараметров HistGradientBoosting

    Args:
        x_train: Признаки обучающей выборки
        y_train: Метки обучающей выборки

    Returns:
        HistGradientBoostingClassifier: Лучший оценщик поиска
    """
    base = HistGradientBoostingClassifier(random_state=42, class_weight="balanced")
    search = RandomizedSearchCV(
        base,
        param_distributions={
            "max_iter": [100, 200, 300, 400],
            "learning_rate": [0.01, 0.05, 0.1],
            "max_depth": [4, 6, 8, None],
            "min_samples_leaf": [10, 20, 50],
            "l2_regularization": [0.0, 0.1, 1.0],
        },
        n_iter=8,
        scoring="roc_auc",
        cv=3,
        random_state=42,
        n_jobs=-1,
    )
    search.fit(x_train, y_train)

    return search.best_estimator_


def train_and_select(
    limit: int | None = None,
    include_svm: bool = True,
) -> dict[str, Any]:
    """
    Функция обучения кандидатов и сохранения лучшей модели

    Args:
        limit (int | None): Максимум строк; None — все строки
        include_svm (bool): Разрешить SVM на небольших выборках

    Returns:
        dict[str, Any]: Метрики, важность признаков и имя лучшей модели
    """
    x, y = prepare_xy(limit=limit)
    x_train, x_test, y_train, y_test = split_holdout(x, y)
    age_test = x_test["age"]

    use_svm = include_svm and limit is not None and limit <= 5000
    candidates = build_candidates(include_svm=use_svm)

    results: dict[str, Any] = {}
    best_name = None
    best_auc = -1.0
    best_model = None

    for name, model in candidates.items():
        started = time.perf_counter()
        model.fit(x_train, y_train)
        fit_s = time.perf_counter() - started
        proba = model.predict_proba(x_test)[:, 1]
        pred = (proba >= 0.5).astype(int)
        infer_started = time.perf_counter()
        _ = model.predict(x_test.iloc[:1])
        infer_ms = (time.perf_counter() - infer_started) * 1000
        metrics = _metrics(y_test, proba, pred)
        metrics["fit_seconds"] = fit_s
        metrics["infer_ms_one"] = infer_ms
        metrics["fairness"] = fairness_by_age(age_test, y_test, pd.Series(pred, index=y_test.index))
        results[name] = metrics
        if metrics["auc_roc"] > best_auc:
            best_auc = metrics["auc_roc"]
            best_name = name
            best_model = model

    tuned = tune_hist_gbm(x_train, y_train)
    proba = tuned.predict_proba(x_test)[:, 1]
    pred = (proba >= 0.5).astype(int)
    tuned_metrics = _metrics(y_test, proba, pred)
    infer_started = time.perf_counter()
    _ = tuned.predict(x_test.iloc[:1])
    tuned_metrics["infer_ms_one"] = (time.perf_counter() - infer_started) * 1000
    tuned_metrics["fairness"] = fairness_by_age(age_test, y_test, pd.Series(pred, index=y_test.index))
    results["hist_gbm_tuned"] = tuned_metrics
    if tuned_metrics["auc_roc"] > best_auc:
        best_auc = tuned_metrics["auc_roc"]
        best_name = "hist_gbm_tuned"
        best_model = tuned

    control_model = candidates["logreg"]
    post = build_postprocess(best_model, control_model, x_train, x_test, y_train, y_test)
    results[best_name]["fairness_calibrated"] = post["fairness_calibrated"]
    results[best_name].update(post["ranking"])

    settings = get_settings()
    settings.model_file.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(
        {
            "model": best_model,
            "feature_columns": FEATURE_COLUMNS,
            "model_name": best_name,
            "target": TARGET_COLUMN,
            "age_thresholds": post["age_thresholds"],
            "control_model": control_model,
            "control_model_name": "logreg",
        },
        settings.model_file,
    )
    joblib.dump({"feature_columns": FEATURE_COLUMNS}, settings.preprocessor_file)

    x_imp = x_test.sample(n=min(3000, len(x_test)), random_state=42)
    imp = permutation_importance(
        best_model,
        x_imp,
        y_test.loc[x_imp.index],
        scoring="roc_auc",
        n_repeats=3,
        random_state=42,
        n_jobs=-1,
    )
    feature_importance = {
        name: float(val)
        for name, val in sorted(
            zip(FEATURE_COLUMNS, imp.importances_mean),
            key=lambda item: item[1],
            reverse=True,
        )
    }

    payload = {
        "best_model": best_name,
        "best_auc": best_auc,
        "results": results,
        "n_train": int(len(x_train)),
        "n_test": int(len(x_test)),
        "feature_columns": FEATURE_COLUMNS,
        "feature_importance": feature_importance,
        "age_thresholds": post["age_thresholds"],
        "shadow_ab": post["shadow_ab"],
        "hypothesis_h1": {
            "confirmed": (
                feature_importance.get("revolving_util", 0.0)
                + feature_importance.get("total_past_due", 0.0)
                + feature_importance.get("past_due_30_59", 0.0)
            )
            > (feature_importance.get("age", 0.0) + feature_importance.get("num_dependents", 0.0)),
            "top_features": list(feature_importance.keys())[:5],
        },
        "hypotheses": post["hypotheses"],
    }
    METRICS_PATH.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")

    return payload


def load_model_bundle(path: Path | None = None) -> dict[str, Any]:
    """
    Функция загрузки бандла модели с проверкой файла

    Args:
        path (Path | None): Путь к файлу модели; None — путь из настроек

    Returns:
        dict[str, Any]: Бандл модели
    """
    settings = get_settings()
    model_path = path or settings.model_file
    if not model_path.exists():
        raise FileNotFoundError(f"Model file not found: {model_path}")

    bundle = joblib.load(model_path)
    required = {"model", "feature_columns", "model_name"}
    missing = required - set(bundle)
    if missing:
        raise ValueError(f"Model bundle missing keys: {sorted(missing)}")

    return bundle


def predict_proba_one(
    features: dict[str, float],
    bundle: dict[str, Any] | None = None,
) -> tuple[float, float]:
    """
    Функция инференса одного клиента

    Args:
        features (dict[str, float]): Признаки клиента
        bundle (dict[str, Any] | None): Бандл модели; None — загрузка с диска

    Returns:
        tuple[float, float]: Вероятность дефолта и задержка в миллисекундах
    """
    bundle = bundle or load_model_bundle()
    columns = bundle["feature_columns"]
    row = pd.DataFrame([[features[c] for c in columns]], columns=columns)
    started = time.perf_counter()
    proba = float(bundle["model"].predict_proba(row)[0, 1])
    latency_ms = (time.perf_counter() - started) * 1000

    return proba, latency_ms


def split_holdout(x: pd.DataFrame, y: pd.Series) -> tuple[pd.DataFrame, pd.DataFrame, pd.Series, pd.Series]:
    """
    Функция разбиения на train/test (80/20, stratify)

    Args:
        x (pd.DataFrame): Признаки
        y (pd.Series): Целевая переменная

    Returns:
        tuple[pd.DataFrame, pd.DataFrame, pd.Series, pd.Series]: x_train, x_test, y_train, y_test
    """
    return train_test_split(x, y, test_size=0.2, random_state=42, stratify=y)


def build_postprocess(
    model: Any,
    control_model: Any,
    x_train: pd.DataFrame,
    x_test: pd.DataFrame,
    y_train: pd.Series,
    y_test: pd.Series,
) -> dict[str, Any]:
    """
    Функция расчёта age-порогов и shadow A/B для challenger против control

    Args:
        model (Any): Challenger — лучшая модель
        control_model (Any): Control — обученная на train LogReg
        x_train (pd.DataFrame): Признаки train
        x_test (pd.DataFrame): Признаки holdout
        y_train (pd.Series): Метки train
        y_test (pd.Series): Метки holdout

    Returns:
        dict[str, Any]: age_thresholds, fairness_calibrated, shadow_ab, ranking и hypotheses
    """
    proba_train = pd.Series(model.predict_proba(x_train)[:, 1], index=x_train.index)
    proba_test = pd.Series(model.predict_proba(x_test)[:, 1], index=x_test.index)
    thresholds = calibrate_age_thresholds(proba_train, x_train["age"], y_train)
    pred = apply_thresholds(proba_test, x_test["age"], thresholds)
    fairness = fairness_by_age(x_test["age"], y_test, pred)
    calibrated = {
        **fairness,
        **_metrics(y_test, proba_test, pred),
        "age_thresholds": thresholds,
    }
    control_proba = control_model.predict_proba(x_test)[:, 1]
    control_pred = (control_proba >= DEFAULT_THRESHOLD).astype(int)
    auc_control = float(roc_auc_score(y_test, control_proba))
    auc_challenger = float(roc_auc_score(y_test, proba_test))
    gain_low, gain_high = bootstrap_auc_gain(y_test, proba_test.to_numpy(), control_proba)

    return {
        "age_thresholds": thresholds,
        "fairness_calibrated": calibrated,
        "shadow_ab": {
            "control": "logreg",
            "auc_control": auc_control,
            "auc_challenger": auc_challenger,
            "gain": auc_challenger - auc_control,
            "agreement": float((control_pred == pred.to_numpy()).mean()),
            "n_holdout": int(len(y_test)),
            "gain_ci_low": gain_low,
            "gain_ci_high": gain_high,
        },
        "ranking": ranking_metrics(y_test, proba_test),
        "hypotheses": hypothesis_tests(model, x_test, y_test, proba_test, control_proba, pred),
    }


def postprocess_existing(path: Path | None = None) -> dict[str, Any]:
    """
    Функция калибровки age-порогов и shadow A/B для сохранённой модели без HPO

    Args:
        path (Path | None): Путь к model.joblib; по умолчанию из настроек

    Returns:
        dict[str, Any]: Обновлённое содержимое metrics.json
    """
    settings = get_settings()
    model_path = path or settings.model_file
    bundle = load_model_bundle(model_path)
    metrics = json.loads(METRICS_PATH.read_text(encoding="utf-8"))
    model_metrics = metrics["results"][bundle["model_name"]]
    x, y = prepare_xy()
    x_train, x_test, y_train, y_test = split_holdout(x, y)
    control_model = build_candidates(include_svm=False)["logreg"].fit(x_train, y_train)
    post = build_postprocess(bundle["model"], control_model, x_train, x_test, y_train, y_test)
    bundle.update(
        age_thresholds=post["age_thresholds"],
        control_model=control_model,
        control_model_name="logreg",
    )
    tmp_path = model_path.with_name(model_path.name + ".tmp")
    joblib.dump(bundle, tmp_path)
    tmp_path.replace(model_path)
    model_metrics["fairness_calibrated"] = post["fairness_calibrated"]
    model_metrics.update(post["ranking"])
    metrics["age_thresholds"] = post["age_thresholds"]
    metrics["shadow_ab"] = post["shadow_ab"]
    metrics["hypotheses"] = post["hypotheses"]
    METRICS_PATH.write_text(json.dumps(metrics, indent=2, default=str), encoding="utf-8")

    return metrics


def bootstrap_auc_gain(
    y_true: pd.Series,
    proba: np.ndarray,
    control_proba: np.ndarray,
    rounds: int = BOOTSTRAP_ROUNDS,
) -> tuple[float, float]:
    """
    Функция оценки 95%-интервала разницы AUC challenger и control бутстрэпом по holdout

    Args:
        y_true (pd.Series): Истинные метки holdout
        proba (np.ndarray): Вероятности challenger
        control_proba (np.ndarray): Вероятности control
        rounds (int): Число бутстрэп-выборок

    Returns:
        tuple[float, float]: Нижняя и верхняя граница интервала
    """
    low, high = np.percentile(_bootstrap_auc_diffs(y_true, proba, control_proba, rounds), [2.5, 97.5])
    return float(low), float(high)


def ranking_metrics(y_true: pd.Series, proba: pd.Series) -> dict[str, float]:
    """
    Функция расчёта банковских метрик ранжирования Gini и KS

    Args:
        y_true (pd.Series): Истинные метки
        proba (pd.Series): Вероятности дефолта

    Returns:
        dict[str, float]: Gini и статистика Колмогорова-Смирнова
    """
    fpr, tpr, _ = roc_curve(y_true, proba)
    return {
        "gini": float(2 * roc_auc_score(y_true, proba) - 1),
        "ks": float((tpr - fpr).max()),
    }


def hypothesis_tests(
    model: Any,
    x_test: pd.DataFrame,
    y_test: pd.Series,
    proba: pd.Series,
    control_proba: np.ndarray,
    pred_calibrated: pd.Series,
    rounds: int = BOOTSTRAP_ROUNDS,
) -> dict[str, Any]:
    """
    Функция статистической проверки гипотез H1-H3 на holdout при уровне значимости ALPHA

    Args:
        model (Any): Challenger — лучшая модель
        x_test (pd.DataFrame): Признаки holdout
        y_test (pd.Series): Метки holdout
        proba (pd.Series): Вероятности challenger на holdout
        control_proba (np.ndarray): Вероятности control на holdout
        pred_calibrated (pd.Series): Решения challenger с порогами по возрасту
        rounds (int): Число бутстрэп-выборок

    Returns:
        dict[str, Any]: Статистики, p-value и вывод по каждой гипотезе
    """
    rng = np.random.default_rng(42)
    shuffled = {}
    for name, columns in (("behaviour", BEHAVIOUR_FEATURES), ("demographic", DEMOGRAPHIC_FEATURES)):
        frame = x_test.copy()
        frame[columns] = frame[columns].to_numpy()[rng.permutation(len(frame))]
        shuffled[name] = model.predict_proba(frame)[:, 1]
    importance_diffs = _bootstrap_auc_diffs(y_test, shuffled["demographic"], shuffled["behaviour"], rounds)
    gains = _bootstrap_auc_diffs(y_test, proba.to_numpy(), control_proba, rounds)
    pred_default = (proba >= DEFAULT_THRESHOLD).astype(int)
    p_default = _fpr_independence_p(x_test["age"], y_test, pred_default)
    p_calibrated = _fpr_independence_p(x_test["age"], y_test, pred_calibrated)
    gap_high = float(np.percentile(_bootstrap_fpr_gaps(x_test["age"], y_test, pred_calibrated, rounds), 95))
    h1_p = float((importance_diffs <= 0).mean())
    h2_p = float((gains <= 0).mean())

    return {
        "alpha": ALPHA,
        "rounds": rounds,
        "h1": {
            "test": "paired bootstrap: AUC drop after shuffling behaviour vs demographic features",
            "auc_drop_behaviour": float(
                roc_auc_score(y_test, proba) - roc_auc_score(y_test, shuffled["behaviour"])
            ),
            "auc_drop_demographic": float(
                roc_auc_score(y_test, proba) - roc_auc_score(y_test, shuffled["demographic"])
            ),
            "p_value": h1_p,
            "confirmed": h1_p < ALPHA,
        },
        "h2": {
            "test": "paired bootstrap: AUC challenger minus AUC control",
            "ci_low": float(np.percentile(gains, 2.5)),
            "ci_high": float(np.percentile(gains, 97.5)),
            "p_value": h2_p,
            "confirmed": h2_p < ALPHA,
        },
        "h3": {
            "test": "chi-square: false declines vs age group; bootstrap upper bound of FPR gap",
            "p_value_default_threshold": p_default,
            "p_value_age_thresholds": p_calibrated,
            "fpr_gap_upper_95": gap_high,
            "confirmed": gap_high < FPR_GAP_TARGET,
        },
    }


def _bootstrap_auc_diffs(
    y_true: pd.Series,
    proba: np.ndarray,
    other_proba: np.ndarray,
    rounds: int,
) -> np.ndarray:
    """
    Вспомогательная функция парного бутстрэпа разницы AUC двух наборов вероятностей

    Args:
        y_true (pd.Series): Истинные метки
        proba (np.ndarray): Вероятности первой модели
        other_proba (np.ndarray): Вероятности второй модели на тех же объектах
        rounds (int): Число бутстрэп-выборок

    Returns:
        np.ndarray: Разницы AUC первой и второй модели по выборкам с обоими классами
    """
    rng = np.random.default_rng(42)
    labels = np.asarray(y_true)
    diffs = []
    for _ in range(rounds):
        idx = rng.integers(0, len(labels), len(labels))
        if labels[idx].min() == labels[idx].max():
            continue
        diffs.append(roc_auc_score(labels[idx], proba[idx]) - roc_auc_score(labels[idx], other_proba[idx]))

    return np.asarray(diffs)


def _fpr_independence_p(ages: pd.Series, y_true: pd.Series, y_pred: pd.Series) -> float:
    """
    Вспомогательная функция p-value хи-квадрат независимости ложных отказов от возрастной группы

    Args:
        ages (pd.Series): Возраст клиентов
        y_true (pd.Series): Истинные метки
        y_pred (pd.Series): Решения: 1 — отказ

    Returns:
        float: p-value; нулевая гипотеза — доля ложных отказов одинакова во всех группах
    """
    negatives = np.asarray(y_true) == 0
    buckets = pd.cut(np.asarray(ages)[negatives], bins=AGE_BINS, right=False, labels=AGE_LABELS)
    table = pd.crosstab(buckets, np.asarray(y_pred)[negatives])
    return float(chi2_contingency(table)[1])


def _bootstrap_fpr_gaps(ages: pd.Series, y_true: pd.Series, y_pred: pd.Series, rounds: int) -> np.ndarray:
    """
    Вспомогательная функция бутстрэп-распределения максимального разрыва FPR по возрастным группам

    Args:
        ages (pd.Series): Возраст клиентов
        y_true (pd.Series): Истинные метки
        y_pred (pd.Series): Решения: 1 — отказ
        rounds (int): Число бутстрэп-выборок

    Returns:
        np.ndarray: Максимальный разрыв FPR по каждой выборке
    """
    rng = np.random.default_rng(42)
    negatives = np.asarray(y_true) == 0
    groups = pd.cut(np.asarray(ages)[negatives], bins=AGE_BINS, right=False, labels=AGE_LABELS).codes
    declined = np.asarray(y_pred)[negatives]
    gaps = []
    for _ in range(rounds):
        idx = rng.integers(0, len(groups), len(groups))
        rates = [declined[idx][groups[idx] == code].mean() for code in np.unique(groups[idx])]
        gaps.append(max(rates) - min(rates))

    return np.asarray(gaps)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--no-svm", action="store_true")
    parser.add_argument("--postprocess", action="store_true")
    args = parser.parse_args()
    if args.postprocess:
        report = postprocess_existing()

        print(json.dumps(report["shadow_ab"], indent=2))

        raise SystemExit(0)

    summary = train_and_select(limit=args.limit, include_svm=not args.no_svm)

    print(
        json.dumps(
            {"best": summary["best_model"], "auc": summary["best_auc"]},
            indent=2,
        )
    )
