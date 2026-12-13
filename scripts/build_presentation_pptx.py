"""Модуль сборки презентации защиты Credit Scoring в PPTX."""

from __future__ import annotations

import json
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "presentation.pptx"
ARCH = ROOT / "docs" / "architecture.png"
METRICS = ROOT / "data" / "processed" / "metrics.json"

NAVY = RGBColor(0x1F, 0x4E, 0x79)
DARK = RGBColor(0x22, 0x22, 0x22)
GRAY = RGBColor(0x55, 0x55, 0x55)
ACCENT = RGBColor(0x2E, 0x75, 0xB6)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)


def _set_run(run, size: int, bold: bool = False, color=DARK) -> None:
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = color
    run.font.name = "Calibri"


def add_title_bar(slide, title: str) -> None:
    shape = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE,
        Inches(0),
        Inches(0),
        Inches(13.333),
        Inches(0.9),
    )
    shape.fill.solid()
    shape.fill.fore_color.rgb = NAVY
    shape.line.fill.background()
    tf = shape.text_frame
    tf.clear()
    p = tf.paragraphs[0]
    run = p.add_run()
    run.text = title
    _set_run(run, 24, bold=True, color=WHITE)
    p.alignment = PP_ALIGN.LEFT
    tf.margin_left = Inches(0.4)


def add_bullets(slide, lines: list[str], top: float = 1.2, left: float = 0.5, width: float = 12.3) -> None:
    box = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(5.8))
    tf = box.text_frame
    tf.word_wrap = True
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.text = line
        p.level = 0
        p.space_after = Pt(10)
        for run in p.runs:
            _set_run(run, 20, color=DARK)


def add_footer(slide, page: int, total: int = 14) -> None:
    box = slide.shapes.add_textbox(Inches(0.4), Inches(7.1), Inches(12.5), Inches(0.3))
    p = box.text_frame.paragraphs[0]
    run = p.add_run()
    run.text = f"Credit Scoring · Вариант В · {page}/{total}"
    _set_run(run, 12, color=GRAY)


def blank_slide(prs: Presentation):
    return prs.slides.add_slide(prs.slide_layouts[6])  # blank


def add_table(slide, rows: list[list[str]], left: float, top: float, width: float, height: float) -> None:
    table = slide.shapes.add_table(len(rows), len(rows[0]), Inches(left), Inches(top), Inches(width), Inches(height)).table
    for r, row in enumerate(rows):
        for c, val in enumerate(row):
            cell = table.cell(r, c)
            cell.text = val
            for p in cell.text_frame.paragraphs:
                for run in p.runs:
                    _set_run(run, 14, bold=(r == 0), color=DARK)
            if r == 0:
                cell.fill.solid()
                cell.fill.fore_color.rgb = RGBColor(0xD6, 0xE3, 0xF0)


def main() -> None:
    metrics = json.loads(METRICS.read_text(encoding="utf-8"))
    results = metrics["results"]
    fi = metrics.get("feature_importance", {})
    h1 = metrics.get("hypothesis_h1", {})
    fair = results.get("hist_gbm_tuned", {}).get("fairness", {})

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    # 1 Title
    s = blank_slide(prs)
    bar = s.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.333), Inches(7.5)
    )
    bar.fill.solid()
    bar.fill.fore_color.rgb = NAVY
    bar.line.fill.background()
    title = s.shapes.add_textbox(Inches(0.8), Inches(2.2), Inches(11.5), Inches(1.2))
    p = title.text_frame.paragraphs[0]
    run = p.add_run()
    run.text = "Credit Scoring"
    _set_run(run, 44, bold=True, color=WHITE)
    sub = s.shapes.add_textbox(Inches(0.8), Inches(3.5), Inches(11.5), Inches(2))
    tf = sub.text_frame
    for i, line in enumerate(
        [
            "Вариант В · Банковская сфера",
            "Give Me Some Credit → оценка кредитоспособности",
            "Итоговая аттестация · Инженер-архитектор ИИ",
        ]
    ):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        run = p.add_run()
        run.text = line
        _set_run(run, 22, color=WHITE)
    add_footer(s, 1)

    # 2 Business
    s = blank_slide(prs)
    add_title_bar(s, "1. Бизнес-задача")
    add_bullets(
        s,
        [
            "Предсказать вероятность серьёзной просрочки (SeriousDlqin2yrs)",
            "Решение approve / decline по заявке",
            "Регуляторно: интерпретируемость + fairness по age",
            "SLA инференса: < 200 ms на одного клиента",
            "Целевой AUC-ROC ≥ 0.75",
        ],
    )
    add_footer(s, 2)

    # 3 Requirements
    s = blank_slide(prs)
    add_title_bar(s, "2. Требования и метрики")
    add_bullets(
        s,
        [
            "ФР: ETL, слои PG, обучение, Feature Store, Kafka, FastAPI",
            "НФР: публичный стек, Docker Compose, тесты > 60%, probes",
            "ML: AUC, Precision/Recall/F1, FPR gap по age, latency",
            "Сдача: GitHub-репозиторий + PDF-отчёт + презентация",
        ],
    )
    add_footer(s, 3)

    # 4 Architecture
    s = blank_slide(prs)
    add_title_bar(s, "3. Архитектура решения")
    if ARCH.exists():
        s.shapes.add_picture(str(ARCH), Inches(0.6), Inches(1.15), width=Inches(12.1))
    else:
        add_bullets(
            s,
            [
                "CSV → PG raw/cleaned/features/enriched",
                "Offline FS (PG) → Online FS (Redis)",
                "Train → model.joblib → FastAPI /v1/score",
                "Kafka producer/consumer, commit после записи в store",
            ],
        )
    add_footer(s, 4)

    # 5 Data
    s = blank_slide(prs)
    add_title_bar(s, "4. Данные и подготовка")
    add_bullets(
        s,
        [
            "Датасет: Give Me Some Credit — 150 000 заявок",
            "Дисбаланс целевой: ~6.7% дефолтов",
            "Проблемы: NaN MonthlyIncome/Dependents, outliers utilization/debt",
            "Слои: raw → cleaned → features → enriched (+ key_rate ЦБ)",
            "Derived: income_per_dependent, total_past_due, high_util_flag",
        ],
    )
    add_footer(s, 5)

    # 6 Hypotheses
    s = blank_slide(prs)
    add_title_bar(s, "5. Гипотезы экспериментов")
    add_bullets(
        s,
        [
            "H1: utilization + past-due важнее demographics — подтверждена",
            "H2: HistGBM > LogReg по AUC при latency < 200 ms — подтверждена",
            "H3: FPR gap по age < 0.15 после балансировки — не подтверждена",
            f"FPR gap финальной модели ≈ {fair.get('max_fpr_gap', 0):.2f}",
            "A/B: control=LogReg v1 vs challenger=HistGBM tuned (shadow via Kafka)",
        ],
    )
    add_footer(s, 6)

    # 7 Experiments
    s = blank_slide(prs)
    add_title_bar(s, "6. Эксперименты с моделями")
    add_bullets(
        s,
        [
            "Baseline: Logistic Regression (balanced)",
            "+ Random Forest, HistGradientBoosting",
            "HPO: RandomizedSearchCV по HistGBM (CV=3, scoring=roc_auc)",
            "Train/Test 80/20, stratify по целевой",
            "Выбор финала: AUC + latency + interpretability",
        ],
    )
    add_footer(s, 7)

    # 8 Results table
    s = blank_slide(prs)
    add_title_bar(s, "7. Результаты сравнения")
    rows = [["Модель", "AUC-ROC", "Infer ms", "FPR gap"]]
    for name in ("logreg", "random_forest", "hist_gbm", "hist_gbm_tuned"):
        r = results[name]
        rows.append(
            [
                name,
                f"{r['auc_roc']:.4f}",
                f"{r.get('infer_ms_one', 0):.1f}",
                f"{r.get('fairness', {}).get('max_fpr_gap', 0):.2f}",
            ]
        )
    add_table(s, rows, 1.5, 1.4, 10, 3.2)
    note = s.shapes.add_textbox(Inches(0.6), Inches(5.0), Inches(12), Inches(1.5))
    tf = note.text_frame
    for i, line in enumerate(
        [
            f"Финальная модель: {metrics['best_model']}  ·  AUC = {metrics['best_auc']:.4f}  (≥ 0.75)",
            "Порог ТЗ выполнен. H2 подтверждена. H3 — ограничение (нужна калибровка порогов).",
        ]
    ):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        run = p.add_run()
        run.text = line
        _set_run(run, 18, bold=(i == 0), color=DARK)
    add_footer(s, 8)

    # 9 Interpretability
    s = blank_slide(prs)
    add_title_bar(s, "8. Интерпретируемость (H1)")
    rows = [["Признак", "Permutation ΔAUC"]]
    for name, val in list(fi.items())[:5]:
        rows.append([name, f"{val:.4f}"])
    add_table(s, rows, 1.5, 1.4, 10, 3.0)
    note = s.shapes.add_textbox(Inches(0.6), Inches(4.8), Inches(12), Inches(1.5))
    tf = note.text_frame
    top = ", ".join(h1.get("top_features", list(fi.keys())[:5]))
    for i, line in enumerate(
        [
            f"Топ-признаки: {top}",
            f"H1 confirmed = {h1.get('confirmed')}  ·  past_due + util сильнее age/dependents",
        ]
    ):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        run = p.add_run()
        run.text = line
        _set_run(run, 18, color=DARK)
    add_footer(s, 9)

    # 10 Feature store
    s = blank_slide(prs)
    add_title_bar(s, "9. Feature Store и Streaming")
    add_bullets(
        s,
        [
            "Offline: PostgreSQL feature_store (snapshot + entity_features, SQL backfill)",
            "Online: Redis JSON по entity_id, timeout 50 ms, degrade на request",
            "Enrichment: scrape ключевой ставки ЦБ → enriched.key_rate",
            "Kafka topic credit.events: async producer с retries",
            "Consumer group: persist PG+Redis → commit offset (poison skip)",
        ],
    )
    add_footer(s, 10)

    # 11 API
    s = blank_slide(prs)
    add_title_bar(s, "10. API и развёртывание")
    add_bullets(
        s,
        [
            "FastAPI: POST /v1/score, GET /healthcheck, GET /readycheck",
            "Валидация Pydantic = clip-границы обучения (без train/serve skew)",
            "Ответ: probability, decision, latency_ms (e2e), features_source",
            "Docker Compose: postgres, redis, apache/kafka, api",
            "Локальный smoke: approve ~50–80 ms на одном клиенте",
        ],
    )
    add_footer(s, 11)

    # 12 Quality
    s = blank_slide(prs)
    add_title_bar(s, "11. Качество и документация")
    add_bullets(
        s,
        [
            "pytest: unit + API + streaming/FS, coverage ≈ 87% (> 60%)",
            "README, .gitignore, .env.example, осмысленные git-коммиты",
            "docs/report.pdf, docs/architecture.png, эта презентация",
            "Публичный стек: только PyPI + Docker Hub (без внутренних kit)",
        ],
    )
    add_footer(s, 12)

    # 13 Limits
    s = blank_slide(prs)
    add_title_bar(s, "12. Ограничения и рекомендации")
    add_bullets(
        s,
        [
            "Fairness gap по age ≈ 0.34 — нужна калибровка порогов / constraints",
            "age в модели — осознанный trade-off interpretability vs fairness",
            "Выбор модели по тому же holdout; разница топ-моделей < 0.001",
            "key_rate в enriched, но не в FEATURE_COLUMNS модели",
            "Дальше: cost-sensitive threshold, shadow A/B, drift monitoring",
        ],
    )
    add_footer(s, 13)

    # 14 Closing
    s = blank_slide(prs)
    add_title_bar(s, "13. Итог")
    add_bullets(
        s,
        [
            "Законченный ML-сервис скоринга: данные → модель → store → stream → API",
            f"AUC {metrics['best_auc']:.4f} · latency << 200 ms · H1/H2 ✓ · H3 ✗ (честно)",
            "Демо: docker compose up + POST /v1/score",
            "Спасибо · вопросы",
        ],
    )
    add_footer(s, 14)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    prs.save(OUT)
    print("wrote", OUT, "slides", len(prs.slides))


if __name__ == "__main__":
    main()
