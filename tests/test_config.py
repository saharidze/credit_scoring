"""Модуль проверки конфигурации проекта"""

from src.utils.config import PROJECT_ROOT, get_settings


def test_project_root_exists() -> None:
    """Функция проверки наличия requirements и схемы SQL в корне проекта"""
    assert (PROJECT_ROOT / "requirements.txt").exists()
    assert (PROJECT_ROOT / "sql" / "schema.sql").exists()


def test_settings_defaults() -> None:
    """Функция проверки топика Kafka и порта API по умолчанию"""
    settings = get_settings()
    assert settings.kafka_topic == "credit.events"
    assert settings.api_port == 8000
