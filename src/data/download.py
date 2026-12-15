"""Модуль загрузки датасета Give Me Some Credit"""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pandas as pd
import requests

from src.utils.config import PROJECT_ROOT

DATASET_ZIP_URL = "https://www.kaggle.com/api/v1/datasets/download/brycecf/give-me-some-credit-dataset"

RAW_PATH = PROJECT_ROOT / "data" / "raw" / "cs-training.csv"
SAMPLE_PATH = PROJECT_ROOT / "data" / "samples" / "cs-training-sample.csv"

COLUMN_MAP = {
    "Unnamed: 0": "id",
    "SeriousDlqin2yrs": "serious_dlqin2yrs",
    "RevolvingUtilizationOfUnsecuredLines": "revolving_utilization_of_unsecured_lines",
    "age": "age",
    "NumberOfTime30-59DaysPastDueNotWorse": "number_of_time_30_59_days_past_due_not_worse",
    "DebtRatio": "debt_ratio",
    "MonthlyIncome": "monthly_income",
    "NumberOfOpenCreditLinesAndLoans": "number_of_open_credit_lines_and_loans",
    "NumberOfTimes90DaysLate": "number_of_times_90_days_late",
    "NumberRealEstateLoansOrLines": "number_real_estate_loans_or_lines",
    "NumberOfTime60-89DaysPastDueNotWorse": "number_of_time_60_89_days_past_due_not_worse",
    "NumberOfDependents": "number_of_dependents",
}


def download_dataset(dest: Path | None = None, force: bool = False) -> Path:
    """
    Функция скачивания CSV Give Me Some Credit из публичного архива

    Args:
        dest (Path | None): Путь сохранения; None — путь по умолчанию
        force (bool): Скачать заново при уже существующем файле

    Returns:
        Path: Путь к сохранённому CSV
    """
    dest = dest or RAW_PATH
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and not force:
        return dest

    response = requests.get(DATASET_ZIP_URL, timeout=120)
    response.raise_for_status()
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        names = archive.namelist()
        training = next(
            (name for name in names if name.endswith("cs-training.csv")),
            None,
        )
        if training is None:
            raise RuntimeError("cs-training.csv not found in dataset archive")

        dest.write_bytes(archive.read(training))

    return dest


def load_raw_frame(path: Path | None = None) -> pd.DataFrame:
    """
    Функция чтения CSV и нормализации имён колонок

    Args:
        path (Path | None): Путь к CSV; None — скачать датасет

    Returns:
        pd.DataFrame: Сырая таблица с нормализованными колонками
    """
    path = path or download_dataset()
    frame = pd.read_csv(path)
    rename = {src: dst for src, dst in COLUMN_MAP.items() if src in frame.columns}
    frame = frame.rename(columns=rename)
    if "id" not in frame.columns:
        frame.insert(0, "id", range(1, len(frame) + 1))

    return frame


def write_sample(n: int = 500, path: Path | None = None) -> Path:
    """
    Функция записи небольшого сэмпла для тестов и демонстрации

    Args:
        n (int): Число строк сэмпла
        path (Path | None): Путь записи; None — путь по умолчанию

    Returns:
        Path: Путь к записанному сэмплу
    """
    path = path or SAMPLE_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    frame = load_raw_frame().head(n)
    frame.to_csv(path, index=False)

    return path
