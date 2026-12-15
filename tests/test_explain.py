"""Модуль проверки важности признаков и запасной сводки SHAP"""

from unittest.mock import MagicMock, patch

import numpy as np
import pandas as pd

from src.data.clean import FEATURE_COLUMNS
from src.models.explain import feature_importance, shap_summary


def test_feature_importance_from_coef() -> None:
    """Функция проверки важности признаков по коэффициентам модели"""
    model = MagicMock()
    model.named_steps = {
        "clf": MagicMock(coef_=np.ones((1, len(FEATURE_COLUMNS))), feature_importances_=None)
    }
    # remove feature_importances_
    del model.named_steps["clf"].feature_importances_

    x = pd.DataFrame(np.zeros((10, len(FEATURE_COLUMNS))), columns=FEATURE_COLUMNS)
    y = pd.Series([0] * 10)
    with (
        patch("src.models.explain.load_model_bundle", return_value={"model": model}),
        patch("src.models.explain.prepare_xy", return_value=(x, y)),
    ):
        imp = feature_importance(limit=10)
    assert set(imp) == set(FEATURE_COLUMNS)


def test_shap_summary_fallback() -> None:
    """Функция проверки запасного расчёта сводки SHAP без библиотеки shap"""
    model = MagicMock()
    model.feature_importances_ = np.arange(len(FEATURE_COLUMNS), dtype=float)
    x = pd.DataFrame(np.random.randn(20, len(FEATURE_COLUMNS)), columns=FEATURE_COLUMNS)
    y = pd.Series([0] * 20)
    with (
        patch("src.models.explain.load_model_bundle", return_value={"model": model}),
        patch("src.models.explain.prepare_xy", return_value=(x, y)),
        patch.dict("sys.modules", {"shap": None}),
    ):
        # ImportError path via feature_importance fallback inside shap_summary
        result = shap_summary(limit=20)
    assert "mean_abs_shap" in result
