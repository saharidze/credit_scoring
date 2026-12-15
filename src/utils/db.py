"""Модуль подключения к PostgreSQL"""

from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from src.utils.config import PROJECT_ROOT, get_settings

SQL_DIR = PROJECT_ROOT / "sql"


@lru_cache(maxsize=1)
def _default_engine() -> Engine:
    """
    Вспомогательная функция кэшированного подключения по умолчанию

    Returns:
        Engine: Кэшированный SQLAlchemy engine
    """
    return create_engine(get_settings().database_url, pool_pre_ping=True)


def get_engine(url: str | None = None) -> Engine:
    """
    Функция получения SQLAlchemy engine

    Args:
        url (str | None): URL базы данных; None — подключение по умолчанию

    Returns:
        Engine: SQLAlchemy engine
    """
    if url:
        return create_engine(url, pool_pre_ping=True)

    return _default_engine()


@contextmanager
def connection(url: str | None = None) -> Iterator:
    """
    Функция соединения с базой данных внутри транзакции

    Args:
        url (str | None): URL базы данных; None — подключение по умолчанию

    Returns:
        Iterator: Итератор соединения SQLAlchemy
    """
    engine = get_engine(url)
    with engine.begin() as conn:
        yield conn


def execute_sql_file(path: Path, url: str | None = None) -> None:
    """
    Функция выполнения SQL-файла

    Args:
        path (Path): Путь к SQL-файлу
        url (str | None): URL базы данных; None — подключение по умолчанию
    """
    sql = path.read_text(encoding="utf-8")
    with connection(url) as conn:
        conn.execute(text(sql))


def apply_schema(url: str | None = None) -> None:
    """
    Функция наката схем raw, cleaned, features, enriched и feature_store

    Args:
        url (str | None): URL базы данных; None — подключение по умолчанию
    """
    for name in ("schema.sql", "feature_store.sql"):
        execute_sql_file(SQL_DIR / name, url)
