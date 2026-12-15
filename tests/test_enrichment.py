"""Модуль проверки получения ключевой ставки"""

from unittest.mock import MagicMock, patch

from src.enrichment.key_rate import DEFAULT_KEY_RATE, fetch_key_rate


def test_fetch_key_rate_parses_html() -> None:
    """Функция проверки разбора ключевой ставки из HTML"""
    html = "<html><body><table><tr><td>01.01.2025</td><td>16,50</td></tr></table></body></html>"
    response = MagicMock()
    response.text = html
    response.raise_for_status = MagicMock()
    with patch("src.enrichment.key_rate.requests.get", return_value=response):
        rate = fetch_key_rate()
    assert 0 < rate < 40


def test_fetch_key_rate_fallback() -> None:
    """Функция проверки запасного значения ставки при ошибке сети"""
    with patch(
        "src.enrichment.key_rate.requests.get",
        side_effect=RuntimeError("network"),
    ):
        assert fetch_key_rate() == DEFAULT_KEY_RATE


def test_fetch_key_rate_takes_rate_after_date_not_other_numbers() -> None:
    """Функция проверки выбора ставки после даты, а не прочих чисел страницы"""
    html = (
        "<html><body><p>Версия 1.5 от 3.2</p>"
        "<table><tr><td>14.11.2025</td><td>16,50</td></tr></table></body></html>"
    )
    response = MagicMock()
    response.text = html
    response.raise_for_status = MagicMock()
    with patch("src.enrichment.key_rate.requests.get", return_value=response):
        assert fetch_key_rate() == 16.5
