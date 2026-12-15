"""Модуль сборки экземпляра FastAPI-приложения"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

from api.constants import (
    API_DESCRIPTION,
    API_TITLE,
    API_VERSION,
    TAGS_METADATA,
)
from api.deps import warm_model
from api.healthcheck_routers import healthcheck_router
from api.score_routers import score_router
from api.ui_routers import ui_router


@asynccontextmanager
async def lifespan(_: FastAPI):
    """
    Функция жизненного цикла приложения с прогревом модели

    Args:
        _ (FastAPI): Экземпляр приложения
    """
    warm_model()
    yield


def get_app() -> FastAPI:
    """
    Функция создания приложения FastAPI с роутами и OpenAPI

    Returns:
        FastAPI: Собранное приложение
    """
    application = FastAPI(
        title=API_TITLE,
        version=API_VERSION,
        description=API_DESCRIPTION,
        lifespan=lifespan,
        openapi_tags=TAGS_METADATA,
        swagger_ui_parameters={"displayRequestDuration": True, "tryItOutEnabled": True},
    )
    application.include_router(healthcheck_router)
    application.include_router(score_router)
    application.include_router(ui_router)

    return application
