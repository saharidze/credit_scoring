"""Модуль запуска сервиса кредитного скоринга"""

from fastapi import FastAPI
from uvicorn import run

from api.app import get_app
from src.utils.config import get_settings

app: FastAPI = get_app()


if __name__ == "__main__":
    settings = get_settings()
    run("api.main:app", host=settings.api_host, port=settings.api_port, reload=False)
