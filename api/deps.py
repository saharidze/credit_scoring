"""Модуль зависимостей API: бандл модели и общие импорты для роутов"""

from __future__ import annotations

import logging

# Реэкспорт для роутов и патчей тестов (api.deps.*)
from src.feature_store import online as online_fs  # noqa: F401  # pylint: disable=unused-import
from src.models.train import predict_proba_one  # noqa: F401  # pylint: disable=unused-import
from src.models.train import load_model_bundle
from src.utils.config import get_settings
from src.utils.db import get_engine  # noqa: F401  # pylint: disable=unused-import

logger = logging.getLogger(__name__)
_bundle: dict | None = None  # pylint: disable=invalid-name


def get_bundle() -> dict:
    """
    Функция загрузки и кэширования бандла модели

    Returns:
        dict: Загруженный бандл модели
    """
    global _bundle  # pylint: disable=global-statement
    if _bundle is None:
        _bundle = load_model_bundle()
    return _bundle


def warm_model() -> None:
    """Функция прогрева кэша модели при старте приложения"""
    logging.basicConfig(level=get_settings().log_level)
    try:
        get_bundle()
        logger.info("model loaded")
    except Exception:  # pylint: disable=broad-exception-caught
        logger.exception("model not loaded at startup")
