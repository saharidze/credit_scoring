"""Тесты FastAPI скоринга."""

from __future__ import annotations

from unittest.mock import patch

import joblib
import numpy as np
import pytest
from fastapi.testclient import TestClient
from sklearn.linear_model import LogisticRegression

from api.main import app
from src.data.clean import FEATURE_COLUMNS
from src.utils.config import PROJECT_ROOT


@pytest.fixture(scope="module")
def model_bundle(tmp_path_factory):
    rng = np.random.default_rng(42)
    x = rng.normal(size=(200, len(FEATURE_COLUMNS)))
    y = (x[:, 0] + x[:, 3] > 0.5).astype(int)
    model = LogisticRegression(max_iter=500).fit(x, y)
    path = tmp_path_factory.mktemp("model") / "model.joblib"
    bundle = {
        "model": model,
        "feature_columns": FEATURE_COLUMNS,
        "model_name": "logreg_test",
        "target": "serious_dlqin2yrs",
    }
    joblib.dump(bundle, path)
    return path, bundle


@pytest.fixture
def client(model_bundle):
    path, bundle = model_bundle

    def _load(_path=None):
        return bundle

    with (
        patch("api.main.load_model_bundle", side_effect=_load),
        patch("api.main.predict_proba_one") as pred,
        patch("api.main.online_fs.ping", return_value=True),
        patch("api.main.get_engine") as engine,
    ):
        pred.return_value = (0.22, 1.5)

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

        engine.return_value = _Eng()
        # reset cached bundle
        import api.main as main_mod

        main_mod._bundle = bundle
        yield TestClient(app)
        main_mod._bundle = None


def test_healthcheck(client: TestClient) -> None:
    response = client.get("/healthcheck")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_score_approve(client: TestClient) -> None:
    payload = {
        "revolving_util": 0.1,
        "age": 40,
        "past_due_30_59": 0,
        "debt_ratio": 0.2,
        "monthly_income": 7000,
        "num_open_loans": 4,
        "times_90_late": 0,
        "real_estate_loans": 1,
        "past_due_60_89": 0,
        "num_dependents": 1,
    }
    response = client.post("/v1/score", json=payload)
    assert response.status_code == 200
    body = response.json()
    assert body["decision"] == "approve"
    assert body["latency_ms"] < 200
    assert "default_probability" in body


def test_score_validation_error(client: TestClient) -> None:
    response = client.post("/v1/score", json={"age": 10})
    assert response.status_code == 422
