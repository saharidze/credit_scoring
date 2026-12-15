"""Модуль проверки закрытия замечаний ревью N1-N4"""

# pylint: disable=protected-access

import json
from unittest.mock import patch

import redis
from fastapi.testclient import TestClient

import api.deps as deps_mod
from api.main import app
from src.data.clean import MODEL_CLIP_SPECS, derive_score_features
from src.feature_store import online
from src.utils.config import PROJECT_ROOT


def test_metrics_has_importance_without_svm() -> None:
    """Функция проверки метрик важности признаков без SVM"""
    metrics = json.loads((PROJECT_ROOT / "data" / "processed" / "metrics.json").read_text(encoding="utf-8"))
    assert "svm_subsample_3k" not in metrics["results"]
    assert "svm_note" not in metrics["results"]
    assert metrics["hypothesis_h1"]["confirmed"] is True
    assert metrics["feature_importance"]["total_past_due"] > 0


def test_derive_score_features_clips_and_derives() -> None:
    """Функция проверки клиппинга и производных признаков скоринга"""
    out = derive_score_features(
        {
            "revolving_util": 50.0,
            "age": 150,
            "past_due_30_59": 100,
            "debt_ratio": 99.0,
            "monthly_income": 5000.0,
            "num_open_loans": 3,
            "times_90_late": 1,
            "real_estate_loans": 0,
            "past_due_60_89": 1,
            "num_dependents": 0,
        }
    )
    assert out["revolving_util"] == MODEL_CLIP_SPECS["revolving_util"][1]
    assert out["age"] == int(MODEL_CLIP_SPECS["age"][1])
    assert out["total_past_due"] == int(out["past_due_30_59"]) + 1 + 1
    assert out["income_per_dependent"] == 5000.0
    assert out["high_util_flag"] == 1


def test_redis_client_has_timeouts() -> None:
    """Функция проверки таймаутов клиента Redis"""
    online.reset_redis_client()
    with patch("src.feature_store.online.redis.Redis") as redis_cls:
        redis_cls.return_value = redis.Redis(host="localhost")
        online.get_redis_client()
        kwargs = redis_cls.call_args.kwargs
        assert kwargs["socket_timeout"] == online.REDIS_TIMEOUT_S
        assert kwargs["socket_connect_timeout"] == online.REDIS_TIMEOUT_S
    online.reset_redis_client()


def test_score_response_includes_features_source() -> None:
    """Функция проверки источника признаков в ответе скоринга"""
    deps_mod._bundle = {
        "model": object(),
        "feature_columns": [],
        "model_name": "x",
    }
    with (
        patch("api.deps.predict_proba_one", return_value=(0.1, 1.0)),
        patch("api.deps.online_fs.ping", return_value=True),
    ):
        client = TestClient(app)
        response = client.post(
            "/v1/score",
            json={
                "revolving_util": 0.1,
                "age": 40,
                "past_due_30_59": 0,
                "debt_ratio": 0.2,
                "monthly_income": 5000,
                "num_open_loans": 2,
                "times_90_late": 0,
                "real_estate_loans": 0,
                "past_due_60_89": 0,
                "num_dependents": 1,
            },
        )
    assert response.status_code == 200
    assert response.json()["features_source"] == "request"
    deps_mod._bundle = None
