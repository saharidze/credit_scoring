"""Модуль общих тестовых данных и заглушек PostgreSQL и Kafka"""

import json
from unittest.mock import AsyncMock, MagicMock

BUNDLE = {"model": object(), "feature_columns": [], "model_name": "qa_model"}

FEATURE_SNAPSHOT = {
    "entity_id": 1,
    "revolving_util": 0.1,
    "debt_ratio": 0.2,
    "monthly_income": 1000,
    "age": 30,
    "num_open_loans": 1,
    "total_past_due": 0,
    "income_per_dependent": 1000,
    "high_util_flag": 0,
    "key_rate": 16.0,
}

SCORE_PAYLOAD = {
    "revolving_util": 0.1,
    "age": 40,
    "past_due_30_59": 0,
    "debt_ratio": 0.2,
    "monthly_income": 7000,
    "num_open_loans": 4,
    "times_90_late": 0,
    "real_estate_loans": 1,
    "past_due_60_89": 0,
    "num_dependents": 2,
}

STREAM_EVENT = {
    "entity_id": "7",
    "revolving_util": "0.4",
    "debt_ratio": 0.2,
    "monthly_income": 4500,
    "age": 33.0,
    "num_open_loans": 5,
    "total_past_due": 1,
    "income_per_dependent": 4500,
    "high_util_flag": 0,
    "key_rate": 16.0,
}


class FakeConn:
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


class FakeEngine:
    """Движок-заглушка PostgreSQL"""

    def connect(self):
        """Метод открытия соединения-заглушки

        Returns:
            FakeConn: Соединение без обращений к базе
        """
        return FakeConn()


class FakeConsumer:
    """Kafka-консьюмер с заранее заданными сообщениями"""

    def __init__(self, messages):
        self._messages = messages
        self.start = AsyncMock()
        self.stop = AsyncMock()
        self.commit = AsyncMock()

    def __aiter__(self):
        return self._gen()

    async def _gen(self):
        """Вспомогательный метод поочерёдной выдачи сообщений консьюмера"""
        for msg in self._messages:
            yield msg


def kafka_message(offset: int, event: dict) -> MagicMock:
    """Функция сборки сообщения Kafka

    Args:
        offset (int): Смещение сообщения
        event (dict): Тело события

    Returns:
        MagicMock: Сообщение с JSON-телом
    """
    return MagicMock(topic="t", partition=0, offset=offset, value=json.dumps(event).encode("utf-8"))
