"""Доп. тесты readycheck и derived features в score."""

from unittest.mock import patch

from fastapi.testclient import TestClient

from api.main import app
import api.main as main_mod


def test_readycheck_ok() -> None:
    main_mod._bundle = {
        "model": object(),
        "feature_columns": [],
        "model_name": "x",
    }

    class _Conn:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, *args, **kwargs):
            return None

    class _Eng:
        def connect(self):
            return _Conn()

    with (
        patch("api.main.get_engine", return_value=_Eng()),
        patch("api.main.online_fs.ping", return_value=True),
        patch("api.main._get_bundle", return_value=main_mod._bundle),
    ):
        client = TestClient(app)
        response = client.get("/readycheck")
    assert response.status_code == 200
    main_mod._bundle = None


def test_readycheck_redis_down() -> None:
    class _Conn:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, *args, **kwargs):
            return None

    class _Eng:
        def connect(self):
            return _Conn()

    with (
        patch("api.main.get_engine", return_value=_Eng()),
        patch("api.main.online_fs.ping", return_value=False),
    ):
        client = TestClient(app)
        response = client.get("/readycheck")
    assert response.status_code == 503
