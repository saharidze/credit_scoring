"""Модуль проверки загрузки и сэмпла датасета"""

import pandas as pd

from src.data.download import COLUMN_MAP, write_sample
from src.utils.config import PROJECT_ROOT


def test_sample_exists_or_can_be_built() -> None:
    """Функция проверки наличия или сборки сэмпла обучающей выборки"""
    sample = PROJECT_ROOT / "data" / "samples" / "cs-training-sample.csv"
    if not sample.exists():
        raw = PROJECT_ROOT / "data" / "raw" / "cs-training.csv"
        if raw.exists():
            write_sample(100)
        else:
            # Minimal synthetic fallback for offline CI
            frame = pd.DataFrame(
                {
                    "id": [1, 2, 3],
                    "serious_dlqin2yrs": [0, 1, 0],
                    "revolving_utilization_of_unsecured_lines": [0.1, 0.8, 0.2],
                    "age": [30, 40, 50],
                    "number_of_time_30_59_days_past_due_not_worse": [0, 1, 0],
                    "debt_ratio": [0.2, 0.5, 0.1],
                    "monthly_income": [4000, 5000, 6000],
                    "number_of_open_credit_lines_and_loans": [3, 5, 2],
                    "number_of_times_90_days_late": [0, 1, 0],
                    "number_real_estate_loans_or_lines": [1, 0, 1],
                    "number_of_time_60_89_days_past_due_not_worse": [0, 0, 0],
                    "number_of_dependents": [0, 1, 2],
                }
            )
            sample.parent.mkdir(parents=True, exist_ok=True)
            frame.to_csv(sample, index=False)
    assert sample.exists()
    frame = pd.read_csv(sample)
    assert len(frame) >= 3


def test_column_map_covers_target() -> None:
    """Функция проверки отображения целевой колонки в карте имён"""
    assert "SeriousDlqin2yrs" in COLUMN_MAP
    assert COLUMN_MAP["SeriousDlqin2yrs"] == "serious_dlqin2yrs"
