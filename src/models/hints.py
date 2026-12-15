"""Модуль подсказок, какие параметры заявки изменить для одобрения"""

from __future__ import annotations

from typing import Any, Callable

import pandas as pd

from src.data.clean import FEATURE_COLUMNS, derive_score_features
from src.models.decision import decide

# Возраст и иждивенцы не меняются: подсказка не должна зависеть от защищённого признака
HINT_CHANGES: list[tuple[str, str, Callable[[float], float]]] = [
    ("revolving_util", "Снизить загрузку кредитных лимитов до 30%", lambda value: min(value, 0.3)),
    ("debt_ratio", "Снизить долговую нагрузку до 30% дохода", lambda value: min(value, 0.3)),
    ("monthly_income", "Подтвердить доход на 20% выше", lambda value: value * 1.2),
    ("num_open_loans", "Закрыть два кредита", lambda value: max(value - 2, 0)),
]
COMBINED_HINT = "Всё перечисленное вместе"


def _probability(features: dict[str, Any], bundle: dict[str, Any], predict: Callable) -> float:
    """
    Вспомогательная функция расчёта вероятности дефолта по исходным признакам заявки

    Args:
        features (dict[str, Any]): Исходные признаки заявки без производных
        bundle (dict[str, Any]): Бандл модели
        predict (Callable): Функция инференса одного клиента

    Returns:
        float: Вероятность дефолта
    """
    derived = derive_score_features(features)
    proba, _ = predict({col: float(derived[col]) for col in FEATURE_COLUMNS}, bundle=bundle)
    return proba


def build_hints(
    features: dict[str, Any],
    bundle: dict[str, Any],
    predict: Callable,
) -> tuple[float, list[dict[str, Any]]]:
    """
    Функция подбора изменений заявки, снижающих вероятность дефолта

    Args:
        features (dict[str, Any]): Исходные признаки заявки без производных
        bundle (dict[str, Any]): Бандл модели
        predict (Callable): Функция инференса одного клиента

    Returns:
        tuple[float, list[dict[str, Any]]]: Исходная вероятность и подсказки по возрастанию риска
    """
    thresholds = bundle.get("age_thresholds")
    base = _probability(features, bundle, predict)
    hints: list[dict[str, Any]] = []
    combined = dict(features)
    for feature, label, change in HINT_CHANGES:
        suggested = change(features[feature])
        if suggested == features[feature]:
            continue
        proba = _probability({**features, feature: suggested}, bundle, predict)
        if proba >= base:
            continue
        combined[feature] = suggested
        hints.append(
            {
                "feature": feature,
                "label": label,
                "current": features[feature],
                "suggested": suggested,
                "default_probability": proba,
                "decision": decide(proba, features["age"], thresholds)[0],
            }
        )

    if len(hints) > 1:
        proba = _probability(combined, bundle, predict)
        hints.append(
            {
                "feature": None,
                "label": COMBINED_HINT,
                "current": None,
                "suggested": None,
                "default_probability": proba,
                "decision": decide(proba, features["age"], thresholds)[0],
            }
        )

    return base, sorted(hints, key=lambda hint: hint["default_probability"])


# Медианы обучающих данных: с ними сравнивается заявка при расчёте вклада параметра
TYPICAL_BORROWER: dict[str, float] = {
    "revolving_util": 0.15,
    "age": 52,
    "past_due_30_59": 0,
    "debt_ratio": 0.37,
    "monthly_income": 5400,
    "num_open_loans": 8,
    "times_90_late": 0,
    "real_estate_loans": 1,
    "past_due_60_89": 0,
    "num_dependents": 0,
}
WHAT_IF_GRIDS: dict[str, list[float]] = {
    "revolving_util": [step / 10 for step in range(13)],
    "debt_ratio": [step / 10 for step in range(16)],
    "monthly_income": [500, 1000, 1500, 2000, 3000, 4000, 5000, 6500, 8000, 10000, 12500, 15000, 20000],
    "num_open_loans": list(range(21)),
}


def _batch_probabilities(rows: list[dict[str, Any]], bundle: dict[str, Any]) -> list[float]:
    """
    Вспомогательная функция расчёта вероятностей дефолта для набора заявок одним вызовом модели

    Args:
        rows (list[dict[str, Any]]): Исходные признаки заявок без производных
        bundle (dict[str, Any]): Бандл модели

    Returns:
        list[float]: Вероятности дефолта в порядке заявок
    """
    columns = bundle["feature_columns"]
    derived = [derive_score_features(row) for row in rows]
    frame = pd.DataFrame([[float(row[col]) for col in columns] for row in derived], columns=columns)
    return [float(proba) for proba in bundle["model"].predict_proba(frame)[:, 1]]


def build_explanation(features: dict[str, Any], bundle: dict[str, Any]) -> dict[str, Any]:
    """
    Функция расчёта вклада параметров заявки в риск и кривых риска при их изменении

    Args:
        features (dict[str, Any]): Исходные признаки заявки без производных
        bundle (dict[str, Any]): Бандл модели

    Returns:
        dict[str, Any]: Вероятность по заявке, вклады параметров и кривые «что если»
    """
    differing = [name for name, typical in TYPICAL_BORROWER.items() if features[name] != typical]
    grids = {name: sorted({*grid, float(features[name])}) for name, grid in WHAT_IF_GRIDS.items()}
    rows = [features]
    rows += [{**features, name: TYPICAL_BORROWER[name]} for name in differing]
    rows += [{**features, name: value} for name, grid in grids.items() for value in grid]
    probabilities = iter(_batch_probabilities(rows, bundle))

    base = next(probabilities)
    contributions = [
        {"feature": name, "typical": TYPICAL_BORROWER[name], "delta": base - next(probabilities)}
        for name in differing
    ]
    curves = [
        {
            "feature": name,
            "current": features[name],
            "points": [{"value": value, "default_probability": next(probabilities)} for value in grid],
        }
        for name, grid in grids.items()
    ]
    return {
        "default_probability": base,
        "contributions": sorted(contributions, key=lambda item: abs(item["delta"]), reverse=True),
        "curves": curves,
    }
