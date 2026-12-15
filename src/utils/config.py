"""Модуль конфигурации приложения из переменных окружения"""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Настройки приложения кредитного скоринга"""

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"), env_file_encoding="utf-8", extra="ignore"
    )

    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "credit_scoring"
    postgres_user: str = "credit"
    postgres_password: str = "credit"
    database_url: str = "postgresql+psycopg2://credit:credit@localhost:5432/credit_scoring"

    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_db: int = 0

    kafka_bootstrap_servers: str = "localhost:29092"
    kafka_topic: str = "credit.events"
    kafka_group_id: str = "credit-scoring-consumers"

    model_path: str = "data/processed/model.joblib"
    preprocessor_path: str = "data/processed/preprocessor.joblib"
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    log_level: str = "INFO"

    @property
    def model_file(self) -> Path:
        """
        Метод получения пути к файлу модели

        Returns:
            Path: Абсолютный путь к файлу модели
        """
        path = Path(self.model_path)

        return path if path.is_absolute() else PROJECT_ROOT / path

    @property
    def preprocessor_file(self) -> Path:
        """
        Метод получения пути к файлу препроцессора

        Returns:
            Path: Абсолютный путь к файлу препроцессора
        """
        path = Path(self.preprocessor_path)

        return path if path.is_absolute() else PROJECT_ROOT / path


@lru_cache
def get_settings() -> Settings:
    """
    Функция получения кэшированных настроек

    Returns:
        Settings: Настройки приложения
    """
    return Settings()
