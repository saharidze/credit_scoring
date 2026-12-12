"""Тесты enrichment key_rate."""

from unittest.mock import MagicMock, patch

from src.enrichment.key_rate import DEFAULT_KEY_RATE, fetch_key_rate


def test_fetch_key_rate_parses_html() -> None:
    html = "<html><body><table><tr><td>16,50</td></tr></table></body></html>"
    response = MagicMock()
    response.text = html
    response.raise_for_status = MagicMock()
    with patch("src.enrichment.key_rate.requests.get", return_value=response):
        rate = fetch_key_rate()
    assert 0 < rate < 40


def test_fetch_key_rate_fallback() -> None:
    with patch(
        "src.enrichment.key_rate.requests.get",
        side_effect=RuntimeError("network"),
    ):
        assert fetch_key_rate() == DEFAULT_KEY_RATE
