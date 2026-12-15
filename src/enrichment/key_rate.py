"""Модуль обогащения ключевой ставкой ЦБ"""

from __future__ import annotations

import logging
import re

import requests
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

CBR_URL = "https://www.cbr.ru/hd_base/KeyRate/"
DEFAULT_KEY_RATE = 16.0


def fetch_key_rate(timeout: float = 10.0) -> float:
    """
    Функция получения ключевой ставки ЦБ РФ со страницы или запасного значения

    Args:
        timeout (float): Таймаут HTTP-запроса в секундах

    Returns:
        float: Ключевая ставка в процентах
    """
    try:
        response = requests.get(
            CBR_URL,
            timeout=timeout,
            headers={"User-Agent": "credit-scoring-homework/1.0"},
        )
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "lxml")
        text = soup.get_text(" ", strip=True)
        # Table rows: "DD.MM.YYYY 16,00" — ставка идёт после даты
        for raw in re.findall(r"\d{2}\.\d{2}\.\d{4}\s+(\d{1,2}[.,]\d{1,2})", text)[:20]:
            value = float(raw.replace(",", "."))
            if 0 < value < 40:
                return value

    except Exception:  # pylint: disable=broad-exception-caught
        logger.exception("key_rate scrape failed, using default")

    return DEFAULT_KEY_RATE
