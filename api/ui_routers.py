"""Модуль роутера страницы с формой скоринга"""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import FileResponse

from api.constants import UI_PAGE, UI_PATH

ui_router = APIRouter()


@ui_router.get(UI_PATH, include_in_schema=False)
def ui_page() -> FileResponse:
    """
    Функция выдачи HTML-страницы с формой скоринга

    Returns:
        FileResponse: Страница формы
    """
    return FileResponse(UI_PAGE)
