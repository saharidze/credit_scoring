"""Модуль решений по порогам age-бакетов (fairness post-processing)"""

from __future__ import annotations

import numpy as np
import pandas as pd

AGE_BINS = [0, 30, 45, 60, 121]
AGE_LABELS = ["18-29", "30-44", "45-59", "60+"]
DEFAULT_THRESHOLD = 0.5
FPR_GAP_TARGET = 0.15


def age_bucket(age: float) -> str:
    """
    Функция определения age-бакета по возрасту

    Args:
        age (float): Возраст клиента

    Returns:
        str: Метка бакета из AGE_LABELS
    """
    for upper, label in zip(AGE_BINS[1:], AGE_LABELS):
        if age < upper:
            return label

    return AGE_LABELS[-1]


def calibrate_age_thresholds(
    proba: pd.Series,
    age: pd.Series,
    y_true: pd.Series,
    target_fpr: float | None = None,
) -> dict[str, float]:
    """
    Функция калибровки порогов по age-бакетам под целевой FPR

    Args:
        proba (pd.Series): Вероятности дефолта
        age (pd.Series): Возраст клиентов
        y_true (pd.Series): Истинные метки (1 = дефолт)
        target_fpr (float | None): Целевой FPR; по умолчанию глобальный FPR при DEFAULT_THRESHOLD

    Returns:
        dict[str, float]: Порог отказа для каждого бакета из AGE_LABELS
    """
    negatives = (y_true == 0).to_numpy()
    values = np.asarray(proba, dtype=float)
    if target_fpr is None:
        target_fpr = float((values[negatives] >= DEFAULT_THRESHOLD).mean())

    buckets = pd.cut(age, bins=AGE_BINS, right=False, labels=AGE_LABELS).to_numpy()
    thresholds: dict[str, float] = {}
    for label in AGE_LABELS:
        scores = values[negatives & (buckets == label)]
        if scores.size == 0:
            thresholds[label] = DEFAULT_THRESHOLD
            continue

        thresholds[label] = float(np.quantile(scores, 1 - target_fpr))

    return thresholds


def decide(
    proba: float,
    age: float,
    thresholds: dict[str, float] | None = None,
) -> tuple[str, float]:
    """
    Функция решения по вероятности и порогу age-бакета

    Args:
        proba (float): Вероятность дефолта
        age (float): Возраст клиента
        thresholds (dict[str, float] | None): Пороги по бакетам; None → DEFAULT_THRESHOLD

    Returns:
        tuple[str, float]: Решение (decline / approve) и использованный порог
    """
    threshold = (thresholds or {}).get(age_bucket(age), DEFAULT_THRESHOLD)

    return ("decline" if proba >= threshold else "approve"), threshold


def apply_thresholds(
    proba: pd.Series,
    age: pd.Series,
    thresholds: dict[str, float] | None = None,
) -> pd.Series:
    """Функция применения порогов по age-бакетам к выборке

    Args:
        proba (pd.Series): Вероятности дефолта
        age (pd.Series): Возраст клиентов
        thresholds (dict[str, float] | None): Пороги по бакетам; None → DEFAULT_THRESHOLD

    Returns:
        pd.Series: Предсказания (1 = decline, 0 = approve) с индексом proba
    """
    buckets = pd.cut(age, bins=AGE_BINS, right=False, labels=AGE_LABELS).astype(str)
    limits = buckets.map(lambda label: (thresholds or {}).get(label, DEFAULT_THRESHOLD))

    return pd.Series((np.asarray(proba) >= limits.to_numpy()).astype(int), index=proba.index)
