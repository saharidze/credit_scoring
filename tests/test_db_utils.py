"""Модуль проверки утилит работы с базой"""

from pathlib import Path
from unittest.mock import MagicMock, patch

from src.utils import db


def test_apply_schema_reads_files() -> None:
    """Функция проверки чтения файлов схемы при её применении"""
    with patch("src.utils.db.execute_sql_file") as execute:
        db.apply_schema(url="postgresql+psycopg2://x")
    assert execute.call_count == 2


def test_execute_sql_file(tmp_path: Path) -> None:
    """Функция проверки выполнения SQL-файла через соединение

    Args:
        tmp_path (Path): Временный каталог pytest
    """
    sql = tmp_path / "x.sql"
    sql.write_text("SELECT 1;", encoding="utf-8")
    conn = MagicMock()
    with patch("src.utils.db.connection") as connection:
        connection.return_value.__enter__.return_value = conn
        connection.return_value.__exit__.return_value = False
        db.execute_sql_file(sql)
    conn.execute.assert_called_once()


def test_get_engine() -> None:
    """Функция проверки создания движка базы по URL"""
    with patch("src.utils.db.create_engine") as create:
        db.get_engine("postgresql+psycopg2://u:p@localhost/db")
        create.assert_called_once()
