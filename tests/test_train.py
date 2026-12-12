"""Тесты обучения модели на синтетике / sample."""

from pathlib import Path

import joblib
import pandas as pd

from src.data.clean import FEATURE_COLUMNS, build_features
from src.models.train import train_and_select
from src.utils.config import PROJECT_ROOT


def test_train_and_select_on_sample(monkeypatch, tmp_path) -> None:
    sample = PROJECT_ROOT / "data" / "samples" / "cs-training-sample.csv"
    if sample.exists():
        frame = pd.read_csv(sample)
    else:
        frame = pd.DataFrame(
            {
                "id": list(range(100)),
                "serious_dlqin2yrs": [i % 5 == 0 for i in range(100)],
                "revolving_utilization_of_unsecured_lines": [0.1 + (i % 10) / 10 for i in range(100)],
                "age": [25 + (i % 40) for i in range(100)],
                "number_of_time_30_59_days_past_due_not_worse": [i % 3 for i in range(100)],
                "debt_ratio": [0.1 + (i % 7) / 10 for i in range(100)],
                "monthly_income": [3000 + 10 * i for i in range(100)],
                "number_of_open_credit_lines_and_loans": [1 + i % 8 for i in range(100)],
                "number_of_times_90_days_late": [i % 2 for i in range(100)],
                "number_real_estate_loans_or_lines": [i % 3 for i in range(100)],
                "number_of_time_60_89_days_past_due_not_worse": [0 for _ in range(100)],
                "number_of_dependents": [i % 4 for i in range(100)],
            }
        )

    def fake_load(path=None):
        return frame

    model_path = tmp_path / "model.joblib"
    prep_path = tmp_path / "prep.joblib"
    metrics_path = tmp_path / "metrics.json"

    monkeypatch.setattr("src.models.train.load_raw_frame", fake_load)
    monkeypatch.setattr(
        "src.models.train.get_settings",
        lambda: type(
            "S",
            (),
            {
                "model_file": model_path,
                "preprocessor_file": prep_path,
            },
        )(),
    )
    monkeypatch.setattr("src.models.train.METRICS_PATH", metrics_path)

    summary = train_and_select(limit=None, include_svm=False)
    assert summary["best_auc"] >= 0.5
    assert model_path.exists()
    bundle = joblib.load(model_path)
    assert set(bundle["feature_columns"]) == set(FEATURE_COLUMNS)
