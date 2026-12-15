"""Модуль проверки readycheck при доступных и недоступных зависимостях"""

# pylint: disable=protected-access

from unittest.mock import patch

from fastapi.testclient import TestClient

import api.deps as deps_mod
from api.main import app


def test_readycheck_ok() -> None:
    """Функция проверки ответа 200 readycheck при доступных зависимостях"""
    deps_mod._bundle = {
        "model": object(),
        "feature_columns": [],
        "model_name": "x",
    }

    class _Conn:
        """Соединение-заглушка PostgreSQL"""

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, *_args, **_kwargs):
            """Метод имитации выполнения SQL

            Args:
                _args: Позиционные аргументы вызова
                _kwargs: Именованные аргументы вызова

            Returns:
                None: Пустой результат
            """
            return None

    class _Eng:
        """Движок-заглушка PostgreSQL"""

        def connect(self):
            """Метод открытия соединения-заглушки

            Returns:
                _Conn: Соединение без обращений к базе
            """
            return _Conn()

    with (
        patch("api.deps.get_engine", return_value=_Eng()),
        patch("api.deps.online_fs.ping", return_value=True),
        patch("api.deps.get_bundle", return_value=deps_mod._bundle),
    ):
        client = TestClient(app)
        response = client.get("/readycheck")
    assert response.status_code == 200
    deps_mod._bundle = None


def test_readycheck_redis_down() -> None:
    """Функция проверки ответа 503 readycheck при недоступном Redis"""

    class _Conn:
        """Соединение-заглушка PostgreSQL"""

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, *_args, **_kwargs):
            """Метод имитации выполнения SQL

            Args:
                _args: Позиционные аргументы вызова
                _kwargs: Именованные аргументы вызова

            Returns:
                None: Пустой результат
            """
            return None

    class _Eng:
        """Движок-заглушка PostgreSQL"""

        def connect(self):
            """Метод открытия соединения-заглушки

            Returns:
                _Conn: Соединение без обращений к базе
            """
            return _Conn()

    with (
        patch("api.deps.get_engine", return_value=_Eng()),
        patch("api.deps.online_fs.ping", return_value=False),
    ):
        client = TestClient(app)
        response = client.get("/readycheck")
    assert response.status_code == 503
