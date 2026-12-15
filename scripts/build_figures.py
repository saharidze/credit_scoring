"""Модуль построения графиков для презентации и отчёта (запуск: python -m scripts.build_figures)"""

from __future__ import annotations

import json

import matplotlib.pyplot as plt
from sklearn.metrics import roc_auc_score, roc_curve

from scripts.build_presentation_pptx import FEATURE_LABELS, FIGURES, FONT, METRICS, MODEL_LABELS, num, pct
from src.models.train import load_model_bundle, prepare_xy, split_holdout

BLUE_HEX = "#208FEB"
MUTED_HEX = "#979CB9"
TEXT_HEX = "#262525"
GRID_HEX = "#E7E9F1"
TOP_FEATURES = 8


def _style_axes(ax) -> None:
    """Вспомогательная функция оформления осей в стиле презентации

    Args:
        ax: Оси matplotlib
    """
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(MUTED_HEX)
    ax.tick_params(colors=TEXT_HEX, labelsize=18)
    ax.grid(color=GRID_HEX, linewidth=1)
    ax.set_axisbelow(True)


def plot_roc(metrics: dict) -> None:
    """Функция построения ROC-кривых лучшей и контрольной модели на отложенной выборке

    Args:
        metrics (dict): Содержимое metrics.json
    """
    bundle = load_model_bundle()
    x, y = prepare_xy()
    _, x_test, _, y_test = split_holdout(x, y)
    curves = [
        (bundle["model"], MODEL_LABELS[metrics["best_model"]], BLUE_HEX),
        (bundle["control_model"], MODEL_LABELS["logreg"], MUTED_HEX),
    ]
    fig, ax = plt.subplots(figsize=(6.8, 6.2))
    for model, label, color in curves:
        proba = model.predict_proba(x_test)[:, 1]
        fpr, tpr, _ = roc_curve(y_test, proba)
        auc = num(roc_auc_score(y_test, proba), 3)
        ax.plot(fpr, tpr, color=color, linewidth=3, label=f"{label}, AUC {auc}")
    ax.plot([0, 1], [0, 1], color=MUTED_HEX, linestyle="--", linewidth=1.5, label="Случайное угадывание")
    ax.set_xlabel("Отказы надёжным", fontsize=18, color=TEXT_HEX)
    ax.set_ylabel("Найдено дефолтов", fontsize=18, color=TEXT_HEX)
    ax.xaxis.set_major_formatter(lambda value, _: pct(value))
    ax.yaxis.set_major_formatter(lambda value, _: pct(value))
    ax.legend(loc="lower right", fontsize=15, frameon=False)
    _style_axes(ax)
    fig.tight_layout()
    fig.savefig(FIGURES / "roc.png", dpi=200)
    plt.close(fig)


def plot_importance(metrics: dict) -> None:
    """Функция построения диаграммы падения AUC при перемешивании признаков

    Args:
        metrics (dict): Содержимое metrics.json
    """
    items = list(metrics["feature_importance"].items())[:TOP_FEATURES][::-1]
    labels = [FEATURE_LABELS.get(name, name) for name, _ in items]
    values = [value for _, value in items]
    colors = [BLUE_HEX if name in ("total_past_due", "revolving_util") else MUTED_HEX for name, _ in items]
    fig, ax = plt.subplots(figsize=(18.76, 7.6))
    bars = ax.barh(labels, values, color=colors, height=0.6)
    for rect, value in zip(bars, values):
        ax.text(
            rect.get_width() + 0.001,
            rect.get_y() + rect.get_height() / 2,
            num(value, 3),
            va="center",
            fontsize=20,
            color=TEXT_HEX,
        )
    ax.set_xlabel("Насколько падает AUC, если перемешать признак", fontsize=20, color=TEXT_HEX)
    ax.tick_params(labelsize=20)
    ax.xaxis.set_major_formatter(lambda value, _: num(value))
    _style_axes(ax)
    ax.grid(axis="y", visible=False)
    fig.tight_layout()
    fig.savefig(FIGURES / "importance.png", dpi=200)
    plt.close(fig)


def plot_fpr_by_age(metrics: dict) -> None:
    """Функция построения доли ложных отказов по возрастным группам до и после порогов

    Args:
        metrics (dict): Содержимое metrics.json
    """
    best = metrics["results"][metrics["best_model"]]
    before = best["fairness"]["fpr_by_age"]
    after = best["fairness_calibrated"]["fpr_by_age"]
    thresholds = best["fairness_calibrated"]["age_thresholds"]
    groups = list(before)
    positions = range(len(groups))
    width = 0.38
    fig, ax = plt.subplots(figsize=(18.76, 4.7))
    series = [
        ([p - width / 2 for p in positions], [before[g] for g in groups], MUTED_HEX, "Общий порог 0,5"),
        ([p + width / 2 for p in positions], [after[g] for g in groups], BLUE_HEX, "Свой порог для группы"),
    ]
    for xs, values, color, label in series:
        bars = ax.bar(xs, values, width=width, color=color, label=label)
        for rect, value in zip(bars, values):
            ax.text(
                rect.get_x() + rect.get_width() / 2,
                value + 0.01,
                pct(value),
                ha="center",
                fontsize=20,
                color=TEXT_HEX,
            )
    ax.set_xticks(list(positions), [f"{g} лет, порог {num(thresholds[g])}" for g in groups])
    ax.set_ylabel("Отказы надёжным", fontsize=20, color=TEXT_HEX)
    ax.set_ylim(0, max(before.values()) * 1.25)
    ax.yaxis.set_major_formatter(lambda value, _: pct(value))
    ax.legend(fontsize=18, frameon=False, loc="upper right")
    _style_axes(ax)
    ax.tick_params(labelsize=20)
    ax.grid(axis="x", visible=False)
    fig.tight_layout()
    fig.savefig(FIGURES / "fpr_by_age.png", dpi=200)
    plt.close(fig)


def main() -> None:
    """Функция построения всех графиков в docs/figures"""
    plt.switch_backend("Agg")
    plt.rcParams["font.family"] = FONT
    FIGURES.mkdir(parents=True, exist_ok=True)
    metrics = json.loads(METRICS.read_text(encoding="utf-8"))
    plot_roc(metrics)
    plot_importance(metrics)
    plot_fpr_by_age(metrics)
    print("wrote", sorted(path.name for path in FIGURES.glob("*.png")))


if __name__ == "__main__":
    main()
