"""QA: FastAPI — healthcheck/readycheck, валидация и ветки /v1/score."""

from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

import api.main as main_mod
from api.main import app

BUNDLE = {"model": object(), "feature_columns": [], "model_name": "qa_model"}
PAYLOAD = {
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


class _Conn:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, *args, **kwargs):
        return None


class _Engine:
    def connect(self):
        return _Conn()


class _BrokenEngine:
    def connect(self):
        raise RuntimeError("pg down")


@pytest.fixture
def client():
    main_mod._bundle = BUNDLE
    with (
        patch("api.main.get_engine", return_value=_Engine()),
        patch("api.main.online_fs.ping", return_value=True),
        patch("api.main.online_fs.get_features", return_value=None) as get_fs,
        patch("api.main.predict_proba_one", return_value=(0.1, 1.2)) as pred,
    ):
        test_client = TestClient(app)
        test_client.pred = pred
        test_client.get_fs = get_fs
        yield test_client
    main_mod._bundle = None


def test_healthcheck_ok(client: TestClient) -> None:
    response = client.get("/healthcheck")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readycheck_ready(client: TestClient) -> None:
    response = client.get("/readycheck")
    assert response.status_code == 200
    assert response.json() == {"status": "ready"}


def test_readycheck_postgres_down_503(client: TestClient) -> None:
    with patch("api.main.get_engine", return_value=_BrokenEngine()):
        response = client.get("/readycheck")
    assert response.status_code == 503
    assert response.json()["detail"] == "postgres unavailable"


def test_readycheck_redis_down_503(client: TestClient) -> None:
    with patch("api.main.online_fs.ping", return_value=False):
        response = client.get("/readycheck")
    assert response.status_code == 503
    assert response.json()["detail"] == "redis unavailable"


def test_readycheck_model_missing_503(client: TestClient) -> None:
    main_mod._bundle = None
    with patch("api.main.load_model_bundle", side_effect=FileNotFoundError):
        response = client.get("/readycheck")
    assert response.status_code == 503
    assert response.json()["detail"] == "model unavailable"


def test_score_approve_contract_and_latency(client: TestClient) -> None:
    response = client.post("/v1/score", json=PAYLOAD)
    assert response.status_code == 200
    body = response.json()
    assert body["default_probability"] == 0.1
    assert body["decision"] == "approve"
    assert body["threshold"] == 0.5
    assert body["model_name"] == "qa_model"
    assert body["features_source"] == "request"
    assert 0 <= body["latency_ms"] < 200


@pytest.mark.parametrize(
    "proba,decision",
    [(0.4999, "approve"), (0.5, "decline"), (0.97, "decline")],
)
def test_score_decision_threshold(client: TestClient, proba: float, decision: str) -> None:
    client.pred.return_value = (proba, 1.0)
    assert client.post("/v1/score", json=PAYLOAD).json()["decision"] == decision


def test_score_fills_derived_features(client: TestClient) -> None:
    payload = PAYLOAD | {"revolving_util": 0.9, "past_due_30_59": 1, "times_90_late": 2}
    client.post("/v1/score", json=payload)
    features = client.pred.call_args[0][0]
    assert features["income_per_dependent"] == 3500.0
    assert features["total_past_due"] == 3.0
    assert features["high_util_flag"] == 1.0
    assert "entity_id" not in features


def test_score_uses_online_store_when_entity_id_given(client: TestClient) -> None:
    client.get_fs.return_value = {"age": 61, "monthly_income": 1234.0, "key_rate": 16.0}
    response = client.post("/v1/score", json=PAYLOAD | {"entity_id": 7})
    assert response.status_code == 200
    client.get_fs.assert_called_once_with(7)
    features = client.pred.call_args[0][0]
    assert features["age"] == 61.0
    assert features["monthly_income"] == 1234.0
    assert "key_rate" not in features


def test_score_online_store_miss_keeps_request_values(client: TestClient) -> None:
    client.post("/v1/score", json=PAYLOAD | {"entity_id": 99})
    assert client.pred.call_args[0][0]["age"] == 40.0


def test_score_model_file_missing_503(client: TestClient) -> None:
    client.pred.side_effect = FileNotFoundError
    response = client.post("/v1/score", json=PAYLOAD)
    assert response.status_code == 503
    assert response.json()["detail"] == "model unavailable"


def test_score_internal_error_500_hides_details(client: TestClient) -> None:
    client.pred.side_effect = RuntimeError("secret internal detail")
    response = client.post("/v1/score", json=PAYLOAD)
    assert response.status_code == 500
    assert response.json() == {"detail": "scoring failed"}


@pytest.mark.parametrize(
    "patch_",
    [
        {"age": 17},
        {"age": 101},
        {"revolving_util": -0.1},
        {"revolving_util": 10.1},
        {"monthly_income": -1},
        {"past_due_30_59": 21},
        {"num_dependents": -1},
        {"age": "abc"},
    ],
)
def test_score_rejects_out_of_range_values(client: TestClient, patch_: dict) -> None:
    response = client.post("/v1/score", json=PAYLOAD | patch_)
    assert response.status_code == 422
    client.pred.assert_not_called()


def test_score_rejects_missing_required_field(client: TestClient) -> None:
    payload = {k: v for k, v in PAYLOAD.items() if k != "monthly_income"}
    response = client.post("/v1/score", json=payload)
    assert response.status_code == 422
    assert any("monthly_income" in err["loc"] for err in response.json()["detail"])


def test_score_rejects_empty_body(client: TestClient) -> None:
    assert client.post("/v1/score", json={}).status_code == 422


def test_score_boundary_values_accepted(client: TestClient) -> None:
    payload = PAYLOAD | {"age": 18, "revolving_util": 0, "monthly_income": 0, "num_dependents": 0}
    assert client.post("/v1/score", json=payload).status_code == 200


def test_lifespan_loads_model_and_survives_failure() -> None:
    main_mod._bundle = None
    with patch("api.main.load_model_bundle", side_effect=FileNotFoundError):
        with TestClient(app) as c:  # старт не падает без модели
            assert c.get("/healthcheck").status_code == 200
    with patch("api.main.load_model_bundle", return_value=BUNDLE) as load:
        with TestClient(app):
            load.assert_called_once()
    main_mod._bundle = None


def test_get_bundle_is_cached() -> None:
    main_mod._bundle = None
    loader = MagicMock(return_value=BUNDLE)
    with patch("api.main.load_model_bundle", loader):
        assert main_mod._get_bundle() is main_mod._get_bundle()
    loader.assert_called_once()
    main_mod._bundle = None
