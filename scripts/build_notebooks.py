"""Модуль генерации Jupyter-ноутбуков по блокам задания"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NB_DIR = ROOT / "notebooks"


def nb(cells: list[tuple[str, str]]) -> dict:
    """Функция сборки структуры Jupyter-ноутбука из ячеек

    Args:
        cells (list[tuple[str, str]]): Список пар вида ячейки и её исходного текста

    Returns:
        dict: Документ ноутбука в формате nbformat
    """
    out_cells = []
    for kind, source in cells:
        src = source.strip("\n") + "\n"
        if kind == "markdown":
            out_cells.append(
                {
                    "cell_type": "markdown",
                    "metadata": {},
                    "source": [line + "\n" for line in src.split("\n")],
                }
            )
        else:
            out_cells.append(
                {
                    "cell_type": "code",
                    "execution_count": None,
                    "metadata": {},
                    "outputs": [],
                    "source": [line + "\n" for line in src.split("\n")],
                }
            )
    return {
        "nbformat": 4,
        "nbformat_minor": 5,
        "metadata": {
            "kernelspec": {
                "display_name": "Python 3",
                "language": "python",
                "name": "python3",
            },
            "language_info": {"name": "python", "pygments_lexer": "ipython3"},
        },
        "cells": out_cells,
    }


def write(name: str, cells: list[tuple[str, str]]) -> None:
    """Функция записи ноутбука в каталог notebooks

    Args:
        name (str): Имя файла ноутбука
        cells (list[tuple[str, str]]): Список пар вида ячейки и её исходного текста
    """
    path = NB_DIR / name
    path.write_text(json.dumps(nb(cells), ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote", path)


def main() -> None:
    """Функция генерации четырёх ноутбуков задания"""
    NB_DIR.mkdir(parents=True, exist_ok=True)

    write(
        "01_data_preparation.ipynb",
        [
            (
                "markdown",
                """# 01. Подготовка данных — Give Me Some Credit

Загрузка, EDA, очистка, слои raw/cleaned/features. """
                + "Цель: понять дисбаланс `SeriousDlqin2yrs` и подготовить признаки для скоринга.",
            ),
            (
                "code",
                """import sys
from pathlib import Path
ROOT = Path.cwd().parent if Path.cwd().name == "notebooks" else Path.cwd()
sys.path.insert(0, str(ROOT))

import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns

from src.data.download import download_dataset, load_raw_frame, write_sample
from src.data.clean import clean_frame, build_features

pd.set_option("display.max_columns", 50)
path = download_dataset()
write_sample(500)
raw = load_raw_frame(path)
raw.shape, raw.columns.tolist()""",
            ),
            (
                "markdown",
                "## Структура и статистики",
            ),
            (
                "code",
                """display(raw.head())
display(raw.describe(include="all").T)
print("nulls:")
display(raw.isna().sum())
print("target balance:")
display(raw["serious_dlqin2yrs"].value_counts(normalize=True))""",
            ),
            (
                "markdown",
                "## Корреляции и выбросы",
            ),
            (
                "code",
                """num = raw.select_dtypes("number")
corr = num.corr(numeric_only=True)
plt.figure(figsize=(10, 8))
sns.heatmap(corr, cmap="vlag", center=0)
plt.title("Correlation heatmap")
plt.tight_layout()
plt.show()

fig, axes = plt.subplots(1, 3, figsize=(12, 3))
for ax, col in zip(axes, ["revolving_utilization_of_unsecured_lines", "debt_ratio", "monthly_income"]):
    raw[col].clip(upper=raw[col].quantile(0.99)).hist(ax=ax, bins=40)
    ax.set_title(col)
plt.tight_layout()
plt.show()""",
            ),
            (
                "markdown",
                "## Очистка и feature engineering",
            ),
            (
                "code",
                """cleaned = clean_frame(raw)
features = build_features(raw)
print("cleaned nulls", cleaned.isna().sum().sum())
print("features shape", features.shape)
display(features.head())
features.to_parquet(ROOT / "data" / "processed" / "features.parquet", index=False)
print("saved features.parquet")""",
            ),
            (
                "markdown",
                """## Слои PostgreSQL

При поднятом Postgres: `python -m src.etl_pipeline --limit 5000` → raw / cleaned / features / enriched.""",
            ),
        ],
    )

    write(
        "02_baseline_model.ipynb",
        [
            (
                "markdown",
                """# 02. Baseline — Logistic Regression

Train/test split, базовые метрики классификации, разбор ошибок.""",
            ),
            (
                "code",
                """import sys
from pathlib import Path
ROOT = Path.cwd().parent if Path.cwd().name == "notebooks" else Path.cwd()
sys.path.insert(0, str(ROOT))

import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report, confusion_matrix, roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from src.data.clean import FEATURE_COLUMNS, TARGET_COLUMN, build_features
from src.data.download import load_raw_frame

features = build_features(load_raw_frame())
X = features[FEATURE_COLUMNS]
y = features[TARGET_COLUMN]
X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.2, random_state=42, stratify=y
)

pipe = Pipeline([
    ("scaler", StandardScaler()),
    ("clf", LogisticRegression(max_iter=1000, class_weight="balanced", random_state=42)),
])
pipe.fit(X_train, y_train)
proba = pipe.predict_proba(X_test)[:, 1]
pred = (proba >= 0.5).astype(int)
print("AUC", roc_auc_score(y_test, proba))
print(classification_report(y_test, pred))
print("confusion\\n", confusion_matrix(y_test, pred))""",
            ),
            (
                "markdown",
                "## Ошибки: false negatives важны для риска дефолта",
            ),
            (
                "code",
                """errors = X_test.copy()
errors["y_true"] = y_test.values
errors["y_pred"] = pred
errors["proba"] = proba
fn = errors[(errors.y_true == 1) & (errors.y_pred == 0)]
fp = errors[(errors.y_true == 0) & (errors.y_pred == 1)]
print("FN", len(fn), "FP", len(fp))
display(fn.describe().T.head(8))""",
            ),
        ],
    )

    write(
        "03_model_experiments.ipynb",
        [
            (
                "markdown",
                """# 03. Эксперименты

Сравнение Logistic Regression / Random Forest / HistGradientBoosting / SVM + подбор гиперпараметров.""",
            ),
            (
                "code",
                """import sys, json
from pathlib import Path
ROOT = Path.cwd().parent if Path.cwd().name == "notebooks" else Path.cwd()
sys.path.insert(0, str(ROOT))

from src.models.train import train_and_select

# full dataset; SVM auto-skipped on large runs
summary = train_and_select(limit=None, include_svm=False)
print("best", summary["best_model"], "auc", summary["best_auc"])
for name, metrics in summary["results"].items():
    print(name, {k: round(v, 4) if isinstance(v, float) else v for k, v in metrics.items() """
                + """if k != "fairness"})""",
            ),
            (
                "markdown",
                "Гипотеза: tuned HistGBM бьёт logreg по AUC при latency < 200ms.",
            ),
        ],
    )

    write(
        "04_final_model.ipynb",
        [
            (
                "markdown",
                """# 04. Финальная модель

Выбор лучшей модели, глубокая оценка, интерпретируемость, fairness, подготовка к деплою.""",
            ),
            (
                "code",
                """import sys, json, time
from pathlib import Path
ROOT = Path.cwd().parent if Path.cwd().name == "notebooks" else Path.cwd()
sys.path.insert(0, str(ROOT))

import pandas as pd
from src.models.train import load_model_bundle, prepare_xy, predict_proba_one
from src.models.explain import feature_importance, shap_summary
from src.utils.config import get_settings

bundle = load_model_bundle()
print("model", bundle["model_name"])
metrics = json.loads((ROOT / "data" / "processed" / "metrics.json").read_text())
print(json.dumps({k: metrics[k] for k in ("best_model", "best_auc", "n_train", "n_test")}, indent=2))""",
            ),
            (
                "code",
                """imp = feature_importance()
print("top features", list(imp.items())[:5])
shap_info = shap_summary(limit=2000)
print("shap available", shap_info["available"])
print(list(shap_info["mean_abs_shap"].items())[:5])""",
            ),
            (
                "code",
                """# latency check
X, y = prepare_xy(limit=1000)
row = X.iloc[0].to_dict()
times = []
for _ in range(50):
    _, ms = predict_proba_one(row)
    times.append(ms)
print("p50_ms", sorted(times)[len(times)//2], "max_ms", max(times))
assert max(times) < 200, "inference slower than 200ms"
print("model file", get_settings().model_file)
print("preprocessor", get_settings().preprocessor_file)""",
            ),
        ],
    )


if __name__ == "__main__":
    main()
