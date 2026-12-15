"""Модуль проверки загрузки датасета из архива без сети"""

import io
import zipfile
from pathlib import Path
from unittest.mock import MagicMock, patch

from src.data.download import download_dataset, load_raw_frame


def test_download_dataset_from_zip(tmp_path: Path) -> None:
    """Функция проверки распаковки обучающей выборки из zip-ответа

    Args:
        tmp_path (Path): Временный каталог pytest
    """
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        archive.writestr(
            "cs-training.csv",
            "Unnamed: 0,SeriousDlqin2yrs,RevolvingUtilizationOfUnsecuredLines,age,"
            "NumberOfTime30-59DaysPastDueNotWorse,DebtRatio,MonthlyIncome,"
            "NumberOfOpenCreditLinesAndLoans,NumberOfTimes90DaysLate,"
            "NumberRealEstateLoansOrLines,NumberOfTime60-89DaysPastDueNotWorse,"
            "NumberOfDependents\n"
            "1,0,0.1,30,0,0.2,1000,2,0,0,0,0\n",
        )
    response = MagicMock()
    response.content = buf.getvalue()
    response.raise_for_status = MagicMock()
    dest = tmp_path / "cs-training.csv"
    with patch("src.data.download.requests.get", return_value=response):
        path = download_dataset(dest=dest, force=True)
    assert path.exists()
    frame = load_raw_frame(path)
    assert "serious_dlqin2yrs" in frame.columns
    assert len(frame) == 1
