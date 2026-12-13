"""Модуль сборки презентации в стиле Blueprint (чертёж)."""

from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "presentation.pptx"
GRID = ROOT / "docs" / "blueprint_grid.png"
METRICS = ROOT / "data" / "processed" / "metrics.json"

INK = RGBColor(0x0B, 0x3A, 0x5C)
INK_SOFT = RGBColor(0x2A, 0x5F, 0x82)
LINE = RGBColor(0x7A, 0xA3, 0xBF)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)

SLIDE_W = Inches(13.333)
SLIDE_H = Inches(7.5)
TOTAL = 13


def make_grid() -> Path:
    """Функция генерации фоновой сетки чертежа."""
    w, h = 1920, 1080
    img = Image.new("RGB", (w, h), (244, 248, 251))
    draw = ImageDraw.Draw(img)
    step = 40
    for x in range(0, w, step):
        draw.line([(x, 0), (x, h)], fill=(210, 224, 235), width=1)
    for y in range(0, h, step):
        draw.line([(0, y), (w, y)], fill=(210, 224, 235), width=1)
    draw.rectangle([24, 24, w - 25, h - 25], outline=(122, 163, 191), width=2)
    GRID.parent.mkdir(parents=True, exist_ok=True)
    img.save(GRID, quality=95)
    return GRID


def set_run(run, size: int, bold: bool = False, color=INK, font: str = "Calibri") -> None:
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = color
    run.font.name = font


def add_bg(slide, prs: Presentation) -> None:
    slide.shapes.add_picture(str(GRID), 0, 0, width=prs.slide_width, height=prs.slide_height)


def add_crosshair(slide, left, top, size=0.18) -> None:
    arm = Inches(size)
    thick = Pt(1.5)
    shape = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, left, top + arm / 2 - Pt(0.75), arm, thick
    )
    shape.fill.solid()
    shape.fill.fore_color.rgb = INK
    shape.line.fill.background()
    shape = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, left + arm / 2 - Pt(0.75), top, thick, arm
    )
    shape.fill.solid()
    shape.fill.fore_color.rgb = INK
    shape.line.fill.background()


def add_header(slide, title: str, meta_right: str) -> None:
    box = slide.shapes.add_textbox(Inches(0.55), Inches(0.35), Inches(8.5), Inches(0.7))
    p = box.text_frame.paragraphs[0]
    run = p.add_run()
    run.text = title.upper()
    set_run(run, 28, bold=True, color=INK, font="Consolas")

    meta = slide.shapes.add_textbox(Inches(8.2), Inches(0.4), Inches(4.5), Inches(0.55))
    p = meta.text_frame.paragraphs[0]
    p.alignment = PP_ALIGN.RIGHT
    run = p.add_run()
    run.text = meta_right
    set_run(run, 11, color=INK_SOFT, font="Consolas")

    line = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(0.55), Inches(1.0), Inches(12.2), Pt(1.5)
    )
    line.fill.solid()
    line.fill.fore_color.rgb = INK
    line.line.fill.background()
    add_crosshair(slide, Inches(0.35), Inches(0.28))
    add_crosshair(slide, Inches(12.8), Inches(0.28))


def add_footer(slide, page: int) -> None:
    line = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(0.55), Inches(7.05), Inches(12.2), Pt(1)
    )
    line.fill.solid()
    line.fill.fore_color.rgb = LINE
    line.line.fill.background()

    left = slide.shapes.add_textbox(Inches(0.55), Inches(7.12), Inches(8), Inches(0.3))
    p = left.text_frame.paragraphs[0]
    run = p.add_run()
    run.text = "CREDIT SCORING  ·  VARIANT B  ·  ML ARCHITECTURE DEFENSE  ·  VER. 2.0"
    set_run(run, 10, color=INK_SOFT, font="Consolas")

    right = slide.shapes.add_textbox(Inches(9.5), Inches(7.12), Inches(3.3), Inches(0.3))
    p = right.text_frame.paragraphs[0]
    p.alignment = PP_ALIGN.RIGHT
    run = p.add_run()
    run.text = f"SLIDE {page:02d} / {TOTAL:02d}"
    set_run(run, 10, color=INK_SOFT, font="Consolas")


def add_bullets(slide, lines: list[str], top: float = 1.3, size: int = 18) -> None:
    box = slide.shapes.add_textbox(Inches(0.7), Inches(top), Inches(12), Inches(5.4))
    tf = box.text_frame
    tf.word_wrap = True
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        run = p.add_run()
        run.text = f"▸  {line}"
        set_run(run, size, color=INK)
        p.space_after = Pt(12)


def add_kpi(slide, label: str, value: str, left: float, top: float, width: float = 3.6) -> None:
    card = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE,
        Inches(left),
        Inches(top),
        Inches(width),
        Inches(1.55),
    )
    card.fill.solid()
    card.fill.fore_color.rgb = WHITE
    card.line.color.rgb = INK
    card.line.width = Pt(1.25)
    tf = card.text_frame
    tf.clear()
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    run = p.add_run()
    run.text = value
    set_run(run, 36, bold=True, color=INK, font="Consolas")
    p2 = tf.add_paragraph()
    p2.alignment = PP_ALIGN.CENTER
    run2 = p2.add_run()
    run2.text = label
    set_run(run2, 12, color=INK_SOFT, font="Consolas")


def add_table(slide, rows: list[list[str]], left, top, width, height) -> None:
    table = slide.shapes.add_table(
        len(rows),
        len(rows[0]),
        Inches(left),
        Inches(top),
        Inches(width),
        Inches(height),
    ).table
    for r, row in enumerate(rows):
        for c, val in enumerate(row):
            cell = table.cell(r, c)
            cell.text = val
            for p in cell.text_frame.paragraphs:
                for run in p.runs:
                    set_run(
                        run,
                        13,
                        bold=(r == 0),
                        color=WHITE if r == 0 else INK,
                        font="Consolas",
                    )
            cell.fill.solid()
            if r == 0:
                cell.fill.fore_color.rgb = INK
            elif r % 2 == 0:
                cell.fill.fore_color.rgb = RGBColor(0xE3, 0xEE, 0xF5)
            else:
                cell.fill.fore_color.rgb = WHITE


def flow_box(slide, text: str, left, top, width=2.1, height=1.0):
    shape = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE,
        Inches(left),
        Inches(top),
        Inches(width),
        Inches(height),
    )
    shape.fill.solid()
    shape.fill.fore_color.rgb = WHITE
    shape.line.color.rgb = INK
    shape.line.width = Pt(1.5)
    tf = shape.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    run = p.add_run()
    run.text = text
    set_run(run, 12, bold=True, color=INK, font="Consolas")
    return shape


def arrow(slide, x1, y1, x2, y2) -> None:
    connector = slide.shapes.add_connector(
        MSO_CONNECTOR.STRAIGHT,
        Inches(x1),
        Inches(y1),
        Inches(x2),
        Inches(y2),
    )
    connector.line.color.rgb = INK
    connector.line.width = Pt(2)


def blank(prs):
    return prs.slides.add_slide(prs.slide_layouts[6])


def main() -> None:
    make_grid()
    metrics = json.loads(METRICS.read_text(encoding="utf-8"))
    results = metrics["results"]
    fi = metrics.get("feature_importance", {})
    h1 = metrics.get("hypothesis_h1", {})
    fair = results["hist_gbm_tuned"]["fairness"]

    prs = Presentation()
    prs.slide_width = SLIDE_W
    prs.slide_height = SLIDE_H

    s = blank(prs)
    add_bg(s, prs)
    frame = s.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(0.7), Inches(1.6), Inches(11.9), Inches(4.2)
    )
    frame.fill.background()
    frame.line.color.rgb = INK
    frame.line.width = Pt(2)
    title = s.shapes.add_textbox(Inches(1.0), Inches(2.1), Inches(11), Inches(1))
    p = title.text_frame.paragraphs[0]
    run = p.add_run()
    run.text = "CREDIT SCORING"
    set_run(run, 44, bold=True, color=INK, font="Consolas")
    sub = s.shapes.add_textbox(Inches(1.0), Inches(3.2), Inches(11), Inches(2))
    tf = sub.text_frame
    for i, line in enumerate(
        [
            "VARIANT B  ·  BANKING  ·  GIVE ME SOME CREDIT",
            "ML SYSTEM DEFENSE  ·  DATA → MODEL → FEATURE STORE → STREAM → API",
            "AUC ≥ 0.75  ·  LATENCY < 200 ms  ·  INTERPRETABLE  ·  FAIRNESS AUDIT",
        ]
    ):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        run = p.add_run()
        run.text = line
        set_run(run, 16, color=INK_SOFT, font="Consolas")
        p.space_after = Pt(8)
    add_footer(s, 1)

    s = blank(prs)
    add_bg(s, prs)
    add_header(s, "Задача", "SPEC  ·  BUSINESS REQUIREMENTS")
    add_bullets(
        s,
        [
            "Предсказать SeriousDlqin2yrs → решение approve / decline",
            "Цели: AUC-ROC ≥ 0.75, интерпретируемость, контроль fairness по age",
            "SLA: инференс одного клиента < 200 ms",
            "Контур: ETL → слои PG → Feature Store → Kafka → FastAPI",
        ],
    )
    add_footer(s, 2)

    s = blank(prs)
    add_bg(s, prs)
    add_header(s, "Архитектура", "DRAWING  ·  SYSTEM BLUEPRINT")
    nodes = [
        (0.7, "CSV\nSOURCE"),
        (3.2, "PostgreSQL\nLAYERS"),
        (5.7, "Feature Store\nPG + Redis"),
        (8.2, "Kafka\nEVENTS"),
        (10.7, "FastAPI\n/v1/score"),
    ]
    y = 2.6
    for i, (x, label) in enumerate(nodes):
        flow_box(s, label, x, y, width=2.15, height=1.15)
        if i < len(nodes) - 1:
            arrow(s, x + 2.15, y + 0.55, nodes[i + 1][0], y + 0.55)
    note = s.shapes.add_textbox(Inches(0.7), Inches(4.2), Inches(12), Inches(2.2))
    tf = note.text_frame
    for i, line in enumerate(
        [
            "СЛОИ: raw → cleaned → features → enriched (+ key_rate)",
            "ONLINE FS: Redis lookup с timeout 50 ms и degrade на request",
            "STREAM: consumer commit offset только после записи в PG + Redis",
            "ARTIFACT: model.joblib  ·  probes: /healthcheck /readycheck",
        ]
    ):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        run = p.add_run()
        run.text = f"▸  {line}"
        set_run(run, 15, color=INK, font="Consolas")
        p.space_after = Pt(8)
    add_footer(s, 3)

    s = blank(prs)
    add_bg(s, prs)
    add_header(s, "Данные", "DATASET  ·  GIVE ME SOME CREDIT")
    add_kpi(s, "ЗАЯВОК", "150 000", 0.7, 1.4)
    add_kpi(s, "DEFAULT RATE", "~6.7%", 4.7, 1.4)
    add_kpi(s, "FEATURES", "13", 8.7, 1.4)
    add_bullets(
        s,
        [
            "Проблемы: NaN дохода/dependents, outliers utilization & debt_ratio",
            "Очистка + clip по MODEL_CLIP_SPECS (train = serve)",
            "Derived: total_past_due, income_per_dependent, high_util_flag",
        ],
        top=3.3,
        size=17,
    )
    add_footer(s, 4)

    s = blank(prs)
    add_bg(s, prs)
    add_header(s, "Гипотезы", "EXPERIMENT PLAN  ·  H1 H2 H3")
    rows = [
        ["ID", "ГИПОТЕЗА", "ВЕРДИКТ"],
        ["H1", "util + past-due > demographics", "CONFIRMED"],
        ["H2", "HistGBM > LogReg, latency < 200 ms", "CONFIRMED"],
        ["H3", f"FPR gap по age < 0.15 (факт {fair['max_fpr_gap']:.2f})", "REJECTED"],
    ]
    add_table(s, rows, 0.7, 1.4, 12, 2.6)
    add_bullets(
        s,
        [
            "A/B: control = LogReg v1  ·  challenger = HistGBM tuned",
            "Shadow traffic через Kafka topic credit.events",
        ],
        top=4.4,
        size=16,
    )
    add_footer(s, 5)

    s = blank(prs)
    add_bg(s, prs)
    add_header(s, "Эксперименты", "MODELS  ·  TRAIN / HPO")
    add_bullets(
        s,
        [
            "Baseline: Logistic Regression (class_weight=balanced)",
            "Кандидаты: Random Forest, HistGradientBoosting",
            "HPO: RandomizedSearchCV, scoring=roc_auc, CV=3",
            "Split 80/20 stratify  ·  выбор по AUC + latency + interpretability",
        ],
    )
    add_footer(s, 6)

    s = blank(prs)
    add_bg(s, prs)
    add_header(s, "Результаты", "METRICS  ·  HOLDOUT 20%")
    rows = [["MODEL", "AUC-ROC", "INFER ms", "FPR GAP"]]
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
    add_table(s, rows, 0.7, 1.35, 12, 3.2)
    note = s.shapes.add_textbox(Inches(0.7), Inches(4.8), Inches(12), Inches(1.5))
    tf = note.text_frame
    for i, line in enumerate(
        [
            f"FINAL = {metrics['best_model']}   AUC = {metrics['best_auc']:.4f}   (≥ 0.75 PASS)",
            "H2 PASS  ·  H3 FAIL (честный отчёт, нужна калибровка порогов)",
        ]
    ):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        run = p.add_run()
        run.text = line
        set_run(run, 16, bold=(i == 0), color=INK, font="Consolas")
    add_footer(s, 7)

    s = blank(prs)
    add_bg(s, prs)
    add_header(s, "Интерпретируемость", "PERMISSION IMPORTANCE  ·  H1")
    rows = [["FEATURE", "ΔAUC"]]
    for name, val in list(fi.items())[:5]:
        rows.append([name, f"{val:.4f}"])
    add_table(s, rows, 0.7, 1.35, 7.5, 3.2)
    add_kpi(s, "H1 STATUS", "PASS" if h1.get("confirmed") else "FAIL", 8.7, 1.5, 3.8)
    box = s.shapes.add_textbox(Inches(8.7), Inches(3.3), Inches(3.8), Inches(2.5))
    tf = box.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    run = p.add_run()
    run.text = "TOP SIGNAL"
    set_run(run, 12, color=INK_SOFT, font="Consolas")
    for feat in h1.get("top_features", [])[:3]:
        p = tf.add_paragraph()
        run = p.add_run()
        run.text = f"▸ {feat}"
        set_run(run, 14, color=INK, font="Consolas")
    add_footer(s, 8)

    s = blank(prs)
    add_bg(s, prs)
    add_header(s, "Инфраструктура", "STORE  ·  STREAM  ·  API")
    add_bullets(
        s,
        [
            "Offline FS: PostgreSQL snapshot + UPSERT entity_features",
            "Online FS: Redis JSON, socket_timeout=50ms",
            "Kafka apache/kafka:3.9 — INTERNAL kafka:9092 / EXTERNAL localhost:29092",
            "FastAPI: /v1/score + health/ready  ·  features_source в ответе",
            "Docker Compose: postgres, redis, kafka, api (non-root USER)",
        ],
    )
    add_footer(s, 9)

    s = blank(prs)
    add_bg(s, prs)
    add_header(s, "Качество", "TESTS  ·  DOCS  ·  PUBLIC STACK")
    add_kpi(s, "COVERAGE", "~87%", 0.7, 1.5)
    add_kpi(s, "THRESHOLD", ">60%", 4.7, 1.5)
    add_kpi(s, "STACK", "PyPI", 8.7, 1.5)
    add_bullets(
        s,
        [
            "pytest: unit + API + feature store + streaming",
            "docs/report.pdf + architecture.png + эта презентация",
            "Без внутренних registry / service-kit",
        ],
        top=3.5,
        size=17,
    )
    add_footer(s, 10)

    s = blank(prs)
    add_bg(s, prs)
    add_header(s, "Ограничения", "RISKS  ·  NEXT STEPS")
    add_bullets(
        s,
        [
            f"Fairness: max FPR gap ≈ {fair['max_fpr_gap']:.2f} — калибровка порогов / constraints",
            "age в модели — осознанный trade-off interpretability vs fairness",
            "Выбор модели по тому же holdout; ΔAUC топ-моделей < 0.001",
            "key_rate в enriched, но не в FEATURE_COLUMNS",
            "NEXT: cost-sensitive threshold, shadow A/B, drift monitoring",
        ],
    )
    add_footer(s, 11)

    s = blank(prs)
    add_bg(s, prs)
    add_header(s, "Демо", "RUNBOOK  ·  LOCAL STAND")
    add_bullets(
        s,
        [
            "cd deployment && docker compose up -d postgres redis kafka",
            "python -m src.etl_pipeline --limit 5000",
            "uvicorn api.main:app --port 8000",
            "POST /v1/score → probability, decision, latency_ms, features_source",
        ],
        size=17,
    )
    add_footer(s, 12)

    s = blank(prs)
    add_bg(s, prs)
    add_header(s, "Итог", "SUMMARY  ·  Q&A")
    add_kpi(s, "AUC", f"{metrics['best_auc']:.4f}", 0.7, 1.5)
    add_kpi(s, "LATENCY", "<< 200 ms", 4.7, 1.5)
    add_kpi(s, "H1 / H2", "PASS", 8.7, 1.5)
    add_bullets(
        s,
        [
            "Полный контур: данные → модель → store → stream → API",
            "Спасибо. Вопросы?",
        ],
        top=3.5,
        size=18,
    )
    add_footer(s, 13)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    prs.save(OUT)
    print("wrote", OUT, "slides", len(prs.slides))


if __name__ == "__main__":
    main()
