"""Модуль роутеров проверки живости и готовности сервиса"""

from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException
from sqlalchemy import text

from api import deps
from api.constants import (
    DETAIL_MODEL_UNAVAILABLE,
    DETAIL_POSTGRES_UNAVAILABLE,
    DETAIL_REDIS_UNAVAILABLE,
    HEALTH_OK_STATUS,
    HEALTHCHECK_PATH,
    HEALTHCHECK_SUMMARY,
    READY_STATUS,
    READYCHECK_PATH,
    READYCHECK_SUMMARY,
    TAG_HEALTH,
)
from api.schemas import HealthResponse

logger = logging.getLogger(__name__)

healthcheck_router = APIRouter(tags=[TAG_HEALTH])


@healthcheck_router.get(HEALTHCHECK_PATH, response_model=HealthResponse, summary=HEALTHCHECK_SUMMARY)
def healthcheck() -> HealthResponse:
    """
    Функция проверки живости сервиса

    Returns:
        HealthResponse: Статус ok
    """
    return HealthResponse(status=HEALTH_OK_STATUS)


@healthcheck_router.get(READYCHECK_PATH, response_model=HealthResponse, summary=READYCHECK_SUMMARY)
def readycheck() -> HealthResponse:
    """
    Функция проверки готовности PostgreSQL, Redis и модели

    Returns:
        HealthResponse: Статус ready
    """
    try:
        with deps.get_engine().connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:
        logger.exception("postgres not ready")
        raise HTTPException(status_code=503, detail=DETAIL_POSTGRES_UNAVAILABLE) from None

    if not deps.online_fs.ping():
        raise HTTPException(status_code=503, detail=DETAIL_REDIS_UNAVAILABLE)

    try:
        deps.get_bundle()
    except Exception:
        logger.exception("model not ready")
        raise HTTPException(status_code=503, detail=DETAIL_MODEL_UNAVAILABLE) from None

    return HealthResponse(status=READY_STATUS)
