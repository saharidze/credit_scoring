"""Модуль интерпретируемости модели и отчёта о справедливости"""

from __future__ import annotations

import logging
from typing import Any

import numpy as np
from sklearn.inspection import permutation_importance

from src.data.clean import FEATURE_COLUMNS
from src.models.train import load_model_bundle, prepare_xy

logger = logging.getLogger(__name__)


def feature_importance(limit: int = 5000) -> dict[str, float]:
    """
    Функция оценки важности признаков модели

    Args:
        limit (int): Максимум строк выборки

    Returns:
        dict[str, float]: Важность признаков по убыванию
    """
    bundle = load_model_bundle()
    model = bundle["model"]
    x, y = prepare_xy(limit=limit)
    x = x[FEATURE_COLUMNS]

    estimator = model
    if hasattr(model, "named_steps") and "clf" in model.named_steps:
        estimator = model.named_steps["clf"]

    if hasattr(estimator, "feature_importances_"):
        values = estimator.feature_importances_
    elif hasattr(estimator, "coef_"):
        values = np.abs(np.ravel(estimator.coef_))
    else:
        values = permutation_importance(
            model, x, y, scoring="roc_auc", n_repeats=5, random_state=42
        ).importances_mean

    return {
        name: float(val)
        for name, val in sorted(zip(FEATURE_COLUMNS, values), key=lambda item: item[1], reverse=True)
    }


def shap_summary(limit: int = 1000) -> dict[str, Any]:
    """Функция краткой сводки среднего модуля SHAP

    Args:
        limit (int): Максимум строк выборки

    Returns:
        dict[str, Any]: Доступность SHAP и средние модули вкладов
    """
    try:
        import shap  # pylint: disable=import-outside-toplevel
    except ImportError:
        return {"available": False, "mean_abs_shap": feature_importance(limit)}

    bundle = load_model_bundle()
    model = bundle["model"]
    x, _ = prepare_xy(limit=limit)
    x = x[FEATURE_COLUMNS]
    sample = x.sample(n=min(200, len(x)), random_state=42)

    try:
        if hasattr(model, "named_steps"):
            # linear / pipeline → LinearExplainer or Kernel
            explainer = shap.Explainer(model.predict_proba, sample)
            explanation = explainer(sample)
            values = np.abs(explanation.values[..., 1]).mean(axis=0)  # pylint: disable=no-member
        else:
            explainer = shap.TreeExplainer(model)
            values = np.abs(explainer.shap_values(sample)[1]).mean(axis=0)
            if isinstance(values, list):
                values = np.abs(np.array(values)).mean(axis=0)
        mean_abs = {name: float(val) for name, val in zip(FEATURE_COLUMNS, np.ravel(values))}

        return {"available": True, "mean_abs_shap": mean_abs}
    except Exception:  # pylint: disable=broad-exception-caught
        logger.exception("shap summary failed, using feature_importance")

        return {"available": False, "mean_abs_shap": feature_importance(limit)}
