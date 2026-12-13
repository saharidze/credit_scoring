"""Модуль обучения и сравнения моделей credit scoring."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import joblib
import pandas as pd
from sklearn.ensemble import (
    HistGradientBoostingClassifier,
    RandomForestClassifier,
)
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.inspection import permutation_importance
from sklearn.model_selection import RandomizedSearchCV, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

from src.data.clean import FEATURE_COLUMNS, TARGET_COLUMN, build_features
from src.data.download import load_raw_frame
from src.utils.config import PROJECT_ROOT, get_settings

METRICS_PATH = PROJECT_ROOT / "data" / "processed" / "metrics.json"


def prepare_xy(limit: int | None = None) -> tuple[pd.DataFrame, pd.Series]:
    """Функция подготовки X/y из raw CSV."""
    frame = load_raw_frame()
    if limit is not None:
        frame = frame.head(limit)
    features = build_features(frame)
    return features[FEATURE_COLUMNS], features[TARGET_COLUMN]


def _metrics(y_true, y_prob, y_pred) -> dict[str, float]:
    return {
        "auc_roc": float(roc_auc_score(y_true, y_prob)),
        "precision": float(precision_score(y_true, y_pred, zero_division=0)),
        "recall": float(recall_score(y_true, y_pred, zero_division=0)),
        "f1": float(f1_score(y_true, y_pred, zero_division=0)),
        "accuracy": float(accuracy_score(y_true, y_pred)),
    }


def fairness_by_age(
    ages: pd.Series, y_true: pd.Series, y_pred: pd.Series
) -> dict[str, Any]:
    """Функция оценки fairness: разброс FPR по age-бакетам."""
    buckets = pd.cut(
        ages,
        bins=[0, 30, 45, 60, 121],
        right=False,
        labels=["18-29", "30-44", "45-59", "60+"],
    )
    fprs: dict[str, float] = {}
    for name in ["18-29", "30-44", "45-59", "60+"]:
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
    """Функция словаря кандидатных моделей."""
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
    """Функция подбора гиперпараметров HistGradientBoosting."""
    base = HistGradientBoostingClassifier(
        random_state=42,
        class_weight="balanced",
    )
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
    """Функция обучения кандидатов и сохранения лучшей модели."""
    x, y = prepare_xy(limit=limit)
    ages = x["age"].copy()
    x_train, x_test, y_train, y_test, age_train, age_test = train_test_split(
        x,
        y,
        ages,
        test_size=0.2,
        random_state=42,
        stratify=y,
    )
    del age_train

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
        metrics["fairness"] = fairness_by_age(
            age_test, y_test, pd.Series(pred, index=y_test.index)
        )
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
    tuned_metrics["fairness"] = fairness_by_age(
        age_test, y_test, pd.Series(pred, index=y_test.index)
    )
    results["hist_gbm_tuned"] = tuned_metrics
    if tuned_metrics["auc_roc"] > best_auc:
        best_auc = tuned_metrics["auc_roc"]
        best_name = "hist_gbm_tuned"
        best_model = tuned

    settings = get_settings()
    settings.model_file.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(
        {
            "model": best_model,
            "feature_columns": FEATURE_COLUMNS,
            "model_name": best_name,
            "target": TARGET_COLUMN,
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
        "hypothesis_h1": {
            "confirmed": (
                feature_importance.get("revolving_util", 0.0)
                + feature_importance.get("total_past_due", 0.0)
                + feature_importance.get("past_due_30_59", 0.0)
            )
            > (
                feature_importance.get("age", 0.0)
                + feature_importance.get("num_dependents", 0.0)
            ),
            "top_features": list(feature_importance.keys())[:5],
        },
    }
    METRICS_PATH.write_text(
        json.dumps(payload, indent=2, default=str),
        encoding="utf-8",
    )
    return payload


def load_model_bundle(path: Path | None = None) -> dict[str, Any]:
    """Функция загрузки модели с проверкой файла."""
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
    """Функция инференса одного клиента: (proba, latency_ms)."""
    bundle = bundle or load_model_bundle()
    columns = bundle["feature_columns"]
    row = pd.DataFrame([[features[c] for c in columns]], columns=columns)
    started = time.perf_counter()
    proba = float(bundle["model"].predict_proba(row)[0, 1])
    latency_ms = (time.perf_counter() - started) * 1000
    return proba, latency_ms


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--no-svm", action="store_true")
    args = parser.parse_args()
    summary = train_and_select(limit=args.limit, include_svm=not args.no_svm)
    print(
        json.dumps(
            {"best": summary["best_model"], "auc": summary["best_auc"]},
            indent=2,
        )
    )
