"""Модуль проверки фиксов ревью по важности признаков, яду, схеме и справедливости"""

# pylint: disable=protected-access

from unittest.mock import MagicMock, patch

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sklearn.ensemble import HistGradientBoostingClassifier

import api.deps as deps_mod
from src.data.clean import FEATURE_COLUMNS
from src.models.explain import feature_importance
from src.models.train import fairness_by_age
from streaming import consumer
from tests.stubs import SCORE_PAYLOAD as PAYLOAD
from tests.stubs import FakeConsumer, kafka_message


def test_feature_importance_hist_gbm_uses_permutation() -> None:
    """Функция проверки permutation importance для HistGradientBoosting"""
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
    """Функция проверки возрастного бакета 30 лет и пропуска без негативов"""
    ages = pd.Series([29, 30, 50])
    y_true = pd.Series([0, 0, 1])
    y_pred = pd.Series([1, 0, 1])
    result = fairness_by_age(ages, y_true, y_pred)
    assert result["fpr_by_age"] == {"18-29": 1.0, "30-44": 0.0}


@pytest.mark.parametrize(
    "extra",
    [{"total_past_due": 0}, {"income_per_dependent": 1}, {"high_util_flag": 0}, {"monthly_income": 1e7 + 1}],
)
def test_score_rejects_client_derived_and_huge_income(client: TestClient, extra: dict) -> None:
    """Функция проверки отказа скоринга на производных полях и огромном доходе

    Args:
        client (TestClient): Тестовый клиент API скоринга
        extra (dict): Лишние или запредельные поля запроса
    """
    assert client.post("/v1/score", json=PAYLOAD | extra).status_code == 422


def test_score_redis_failure_degrades(client: TestClient) -> None:
    """Функция проверки деградации скоринга при недоступном Redis

    Args:
        client (TestClient): Тестовый клиент API скоринга
    """
    client.get_fs.side_effect = ConnectionError
    response = client.post("/v1/score", json=PAYLOAD | {"entity_id": 1})
    assert response.status_code == 200
    assert client.pred.call_args.kwargs["bundle"] is deps_mod._bundle


async def test_consume_skips_and_commits_poison_message(stream_event: dict) -> None:
    """Функция проверки пропуска ядовитого сообщения и коммита оффсета

    Args:
        stream_event (dict): Событие потока признаков
    """
    bad = MagicMock(topic="t", partition=0, offset=1, value=b"{not json")
    fake = FakeConsumer([bad, kafka_message(2, stream_event)])
    with (
        patch.object(consumer, "AIOKafkaConsumer", return_value=fake),
        patch.object(consumer, "persist_event") as persist,
    ):
        processed = await consumer.consume_forever(max_messages=1)
    assert processed == 1
    persist.assert_called_once()
    assert [list(c[0][0].values()) for c in fake.commit.call_args_list] == [[2], [3]]
