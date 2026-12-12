"""Тесты фиксов по ревью: permutation importance, poison message, схема, fairness."""

from unittest.mock import MagicMock, patch

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sklearn.ensemble import HistGradientBoostingClassifier

import api.main as main_mod
from api.main import app
from src.data.clean import FEATURE_COLUMNS
from src.models.explain import feature_importance
from src.models.train import fairness_by_age
from streaming import consumer
from tests.test_qa_api import BUNDLE, PAYLOAD
from tests.test_qa_streaming_fs import EVENT, _FakeConsumer, _msg


def test_feature_importance_hist_gbm_uses_permutation() -> None:
    rng = np.random.default_rng(0)
    x = pd.DataFrame(rng.normal(size=(200, len(FEATURE_COLUMNS))), columns=FEATURE_COLUMNS)
    y = (x[FEATURE_COLUMNS[0]] > 0).astype(int)
    model = HistGradientBoostingClassifier(max_iter=20).fit(x, y)
    with (
        patch("src.models.explain.load_model_bundle", return_value={"model": model}),
        patch("src.models.explain.prepare_xy", return_value=(x, y)),
    ):
        imp = feature_importance(limit=200)
    assert next(iter(imp)) == FEATURE_COLUMNS[0]
    assert len(set(imp.values())) > 1


def test_fairness_age_30_goes_to_second_bucket_and_skips_no_negatives() -> None:
    ages = pd.Series([29, 30, 50])
    y_true = pd.Series([0, 0, 1])
    y_pred = pd.Series([1, 0, 1])
    result = fairness_by_age(ages, y_true, y_pred)
    assert result["fpr_by_age"] == {"18-29": 1.0, "30-44": 0.0}


@pytest.fixture
def client():
    main_mod._bundle = BUNDLE
    with (
        patch("api.main.online_fs.get_features") as get_fs,
        patch("api.main.predict_proba_one", return_value=(0.1, 1.2)) as pred,
    ):
        test_client = TestClient(app)
        test_client.pred = pred
        test_client.get_fs = get_fs
        yield test_client
    main_mod._bundle = None


@pytest.mark.parametrize(
    "extra",
    [{"total_past_due": 0}, {"income_per_dependent": 1}, {"high_util_flag": 0}, {"monthly_income": 1e7 + 1}],
)
def test_score_rejects_client_derived_and_huge_income(client: TestClient, extra: dict) -> None:
    assert client.post("/v1/score", json=PAYLOAD | extra).status_code == 422


def test_score_redis_failure_degrades(client: TestClient) -> None:
    client.get_fs.side_effect = ConnectionError
    response = client.post("/v1/score", json=PAYLOAD | {"entity_id": 1})
    assert response.status_code == 200
    assert client.pred.call_args.kwargs["bundle"] is BUNDLE


async def test_consume_skips_and_commits_poison_message() -> None:
    bad = MagicMock(topic="t", partition=0, offset=1, value=b"{not json")
    fake = _FakeConsumer([bad, _msg(2, EVENT)])
    with (
        patch.object(consumer, "AIOKafkaConsumer", return_value=fake),
        patch.object(consumer, "persist_event") as persist,
    ):
        processed = await consumer.consume_forever(max_messages=1)
    assert processed == 1
    persist.assert_called_once()
    assert [list(c[0][0].values()) for c in fake.commit.call_args_list] == [[2], [3]]
