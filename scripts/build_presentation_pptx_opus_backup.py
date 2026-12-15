"""Модуль сборки презентации защиты Credit Scoring в PPTX"""

from __future__ import annotations

import json
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from pptx.oxml.ns import qn
from pptx.oxml.xmlchemy import OxmlElement
from pptx.slide import Slide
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
LIGHT = RGBColor(0xEE, 0xF3, 0xF9)
SKY = RGBColor(0xC9, 0xDB, 0xF0)
GREEN = RGBColor(0x2E, 0x7D, 0x32)
RED = RGBColor(0xC6, 0x28, 0x28)
MINT = RGBColor(0xE3, 0xF2, 0xE6)
ROSE = RGBColor(0xFB, 0xE6, 0xE4)

Style = tuple[int, bool, RGBColor]
Box = tuple[float, float, float, float]

FONT = "Calibri"
KICKER: Style = (14, True, ACCENT)
TITLE: Style = (30, True, NAVY)
BODY: Style = (22, False, DARK)
SMALL: Style = (18, False, DARK)
NOTE: Style = (16, False, GRAY)
CARD_TITLE: Style = (24, True, NAVY)
CARD_SUB: Style = (16, True, ACCENT)
BAR_LABEL: Style = (19, False, DARK)
BAR_VALUE: Style = (20, True, DARK)
CODE: Style = (13, False, GRAY)
TABLE_HEAD: Style = (18, True, WHITE)
TABLE_BEST: Style = (22, True, NAVY)
PILL: Style = (16, True, WHITE)
FOOTER: Style = (11, False, GRAY)
STAT_SIZE = 44

SLIDE_W, SLIDE_H = 40 / 3, 7.5
MARGIN = 0.6
CONTENT_W = SLIDE_W - 2 * MARGIN
TOP = 1.85
TABLE_ROW_H = 0.75
BAR_VALUE_W, BAR_H = 1.1, 0.42
FLOW_GAP = 0.45
BULLET_INDENT = Inches(0.32)
# Поля и встроенный заголовок architecture.png: доли слева, сверху, справа, снизу
ARCH_CROP = (0.025, 0.105, 0.114, 0.15)

AUC_TARGET = 0.75
SLA_MS = 200
FPR_GAP_TARGET = 0.15
AB_MIN_GAIN = 0.02
DEFAULT_SHARE = "6.7%"
COVERAGE = "87%"
TESTS_PASSED = 104

MODEL_LABELS = {
    "logreg": "LogReg (baseline)",
    "random_forest": "Random Forest",
    "hist_gbm": "HistGBM",
    "hist_gbm_tuned": "HistGBM tuned",
}
FEATURE_LABELS = {
    "total_past_due": "Просрочки, всего",
    "revolving_util": "Загрузка кредитных лимитов",
    "age": "Возраст",
    "num_open_loans": "Открытые кредиты",
    "real_estate_loans": "Кредиты под недвижимость",
    "debt_ratio": "Долговая нагрузка",
    "monthly_income": "Месячный доход",
    "times_90_late": "Просрочки 90+ дней",
    "past_due_60_89": "Просрочки 60–89 дней",
    "past_due_30_59": "Просрочки 30–59 дней",
    "num_dependents": "Иждивенцы",
    "high_util_flag": "Флаг высокой загрузки",
    "income_per_dependent": "Доход на иждивенца",
}


def _set_run(run, style: Style) -> None:
    """Вспомогательная функция применения стиля к фрагменту текста

    Args:
        run: Фрагмент текста абзаца.
        style (Style): Размер шрифта, жирность и цвет.
    """
    size, bold, color = style
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = color
    run.font.name = FONT


def _bullet(ppr) -> None:
    """Вспомогательная функция оформления абзаца маркером с висячим отступом

    Args:
        ppr: XML-свойства абзаца a:pPr.
    """
    ppr.set("marL", str(BULLET_INDENT))
    ppr.set("indent", str(-BULLET_INDENT))
    color = OxmlElement("a:buClr")
    rgb = OxmlElement("a:srgbClr")
    rgb.set("val", str(ACCENT))
    color.append(rgb)
    char = OxmlElement("a:buChar")
    char.set("char", "•")
    ppr.append(color)
    ppr.append(char)


def _textbox(slide: Slide, box: Box):
    """Вспомогательная функция создания текстового блока без внутренних полей

    Args:
        slide (Slide): Слайд.
        box (Box): Левый край, верх, ширина и высота в дюймах.

    Returns:
        Текстовый блок с переносом строк.
    """
    shape = slide.shapes.add_textbox(*(Inches(v) for v in box))
    frame = shape.text_frame
    frame.word_wrap = True
    frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0
    return shape


def write(frame, lines: list[tuple[str, Style]], align=PP_ALIGN.LEFT) -> None:
    """Функция записи строк в текстовую рамку, по абзацу на строку

    Args:
        frame: Текстовая рамка блока, фигуры или ячейки.
        lines (list[tuple[str, Style]]): Пары «текст, стиль».
        align: Выравнивание абзацев.
    """
    for i, (text, style) in enumerate(lines):
        par = frame.paragraphs[0] if i == 0 else frame.add_paragraph()
        par.alignment = align
        par.space_after = Pt(4)
        run = par.add_run()
        run.text = text
        _set_run(run, style)


def add_text(
    slide: Slide,
    box: Box,
    lines: list[tuple[str, Style]],
    align=PP_ALIGN.LEFT,
    anchor=MSO_ANCHOR.TOP,
) -> None:
    """Функция добавления текстового блока

    Args:
        slide (Slide): Слайд.
        box (Box): Левый край, верх, ширина и высота в дюймах.
        lines (list[tuple[str, Style]]): Пары «текст, стиль».
        align: Выравнивание абзацев.
        anchor: Вертикальное выравнивание.
    """
    frame = _textbox(slide, box).text_frame
    frame.vertical_anchor = anchor
    write(frame, lines, align)


def add_bullets(slide: Slide, box: Box, items: list, style: Style = BODY) -> None:
    """Функция добавления маркированного списка

    Args:
        slide (Slide): Слайд.
        box (Box): Левый край, верх, ширина и высота в дюймах.
        items (list): Строки или пары «жирное начало, продолжение».
        style (Style): Стиль текста пунктов.
    """
    shape = _textbox(slide, box)
    frame = shape.text_frame
    for i, item in enumerate(items):
        lead, text = item if isinstance(item, tuple) else ("", item)
        par = frame.paragraphs[0] if i == 0 else frame.add_paragraph()
        par.space_after = Pt(style[0] * 0.6)
        if lead:
            run = par.add_run()
            run.text = f"{lead} "
            _set_run(run, (style[0], True, NAVY))
        run = par.add_run()
        run.text = text
        _set_run(run, style)
    for ppr in list(shape.element.iter(qn("a:pPr"))):
        _bullet(ppr)


def add_card(slide: Slide, box: Box, fill: RGBColor = LIGHT, kind=MSO_SHAPE.ROUNDED_RECTANGLE):
    """Функция добавления цветной плашки без контура и тени

    Args:
        slide (Slide): Слайд.
        box (Box): Левый край, верх, ширина и высота в дюймах.
        fill (RGBColor): Цвет заливки.
        kind: Тип фигуры.

    Returns:
        Фигура плашки с центрированной по вертикали рамкой текста.
    """
    shape = slide.shapes.add_shape(kind, *(Inches(v) for v in box))
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill
    shape.line.fill.background()
    shape.shadow.inherit = False
    if kind == MSO_SHAPE.ROUNDED_RECTANGLE:
        shape.adjustments[0] = 0.08
    frame = shape.text_frame
    frame.word_wrap = True
    frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    frame.margin_left = frame.margin_right = Inches(0.2)
    return shape


def add_stat(slide: Slide, box: Box, value: str, label: str, color: RGBColor = NAVY) -> None:
    """Функция добавления карточки с крупной цифрой и подписью

    Args:
        slide (Slide): Слайд.
        box (Box): Левый край, верх, ширина и высота в дюймах.
        value (str): Крупное значение.
        label (str): Подпись под значением.
        color (RGBColor): Цвет значения.
    """
    lines = [(value, (STAT_SIZE, True, color)), (label, NOTE)]
    write(add_card(slide, box).text_frame, lines, PP_ALIGN.CENTER)


def add_header(slide: Slide, kicker: str, title: str) -> None:
    """Функция добавления шапки слайда: раздел, заголовок-вывод и акцентная черта

    Args:
        slide (Slide): Слайд.
        kicker (str): Название раздела над заголовком.
        title (str): Заголовок с главной мыслью слайда.
    """
    add_text(slide, (MARGIN, 0.4, CONTENT_W, 0.3), [(kicker.upper(), KICKER)])
    add_text(slide, (MARGIN, 0.7, CONTENT_W, 0.65), [(title, TITLE)])
    add_card(slide, (MARGIN, 1.42, 1.1, 0.07), ACCENT, MSO_SHAPE.RECTANGLE)


def add_footer(slide: Slide, page: int, total: int) -> None:
    """Функция добавления подвала с номером слайда

    Args:
        slide (Slide): Слайд.
        page (int): Номер слайда.
        total (int): Всего слайдов.
    """
    add_text(
        slide, (MARGIN, 7.02, 8.0, 0.28), [("Credit Scoring · Вариант В · Give Me Some Credit", FOOTER)]
    )
    add_text(
        slide, (SLIDE_W - MARGIN - 2.0, 7.02, 2.0, 0.28), [(f"{page} / {total}", FOOTER)], PP_ALIGN.RIGHT
    )


def add_flow(slide: Slide, box: Box, steps: list[tuple[str, str]]) -> None:
    """Функция добавления цепочки этапов со стрелками

    Args:
        slide (Slide): Слайд.
        box (Box): Левый край, верх, ширина и высота в дюймах.
        steps (list[tuple[str, str]]): Пары «название этапа, пояснение».
    """
    left, top, width, height = box
    step_w = (width - FLOW_GAP * (len(steps) - 1)) / len(steps)
    for i, (title, note) in enumerate(steps):
        x = left + i * (step_w + FLOW_GAP)
        if i:
            arrow = (x - FLOW_GAP + 0.08, top + height / 2 - 0.16, FLOW_GAP - 0.16, 0.32)
            add_card(slide, arrow, ACCENT, MSO_SHAPE.RIGHT_ARROW)
        card = add_card(slide, (x, top, step_w, height))
        write(card.text_frame, [(title, CARD_TITLE), (note, NOTE)], PP_ALIGN.CENTER)


def add_bar_rows(slide: Slide, box: Box, rows: list, color: RGBColor, label_w: float) -> None:
    """Функция добавления горизонтальных полос: подпись, полоса по значению, число

    Args:
        slide (Slide): Слайд.
        box (Box): Левый край, верх, ширина и высота в дюймах.
        rows (list): Тройки «строки подписи, значение, текст значения».
        color (RGBColor): Цвет полос.
        label_w (float): Ширина колонки подписей в дюймах.
    """
    left, top = box[0], box[1]
    row_h = box[3] / len(rows)
    scale = (box[2] - label_w - BAR_VALUE_W) / max(row[1] for row in rows)
    for i, (lines, value, text) in enumerate(rows):
        y = top + i * row_h
        add_text(slide, (left, y, label_w - 0.2, row_h), lines, PP_ALIGN.RIGHT, MSO_ANCHOR.MIDDLE)
        bar_w = max(value * scale, 0.05)
        add_card(slide, (left + label_w, y + (row_h - BAR_H) / 2, bar_w, BAR_H), color, MSO_SHAPE.RECTANGLE)
        add_text(
            slide,
            (left + label_w + bar_w + 0.15, y, BAR_VALUE_W, row_h),
            [(text, BAR_VALUE)],
            anchor=MSO_ANCHOR.MIDDLE,
        )


def add_table(
    slide: Slide,
    origin: tuple[float, float],
    rows: list[list[str]],
    widths: list[float],
    highlight: int,
) -> None:
    """Функция добавления таблицы с тёмной шапкой и выделенной строкой

    Args:
        slide (Slide): Слайд.
        origin (tuple[float, float]): Левый край и верх в дюймах.
        rows (list[list[str]]): Строки таблицы, первая — шапка.
        widths (list[float]): Ширины колонок в дюймах.
        highlight (int): Индекс выделяемой строки.
    """
    table = slide.shapes.add_table(
        len(rows),
        len(widths),
        *(Inches(v) for v in origin),
        Inches(sum(widths)),
        Inches(TABLE_ROW_H * len(rows)),
    ).table
    for column, width in zip(table.columns, widths):
        column.width = Inches(width)
    for r, values in enumerate(rows):
        table.rows[r].height = Inches(TABLE_ROW_H)
        if r == 0:
            fill, style = NAVY, TABLE_HEAD
        elif r == highlight:
            fill, style = MINT, TABLE_BEST
        else:
            fill, style = (WHITE if r % 2 else LIGHT), BODY
        for c, value in enumerate(values):
            cell = table.cell(r, c)
            cell.fill.solid()
            cell.fill.fore_color.rgb = fill
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.margin_left = cell.margin_right = Inches(0.15)
            write(cell.text_frame, [(value, style)], PP_ALIGN.LEFT if c == 0 else PP_ALIGN.CENTER)


def add_hypothesis(slide: Slide, left: float, width: float, item: tuple) -> None:
    """Функция добавления карточки гипотезы с вердиктом и цифрой-доказательством

    Args:
        slide (Slide): Слайд.
        left (float): Левый край карточки в дюймах.
        width (float): Ширина карточки в дюймах.
        item (tuple): Код, вердикт, формулировка и доказательство.
    """
    code, confirmed, claim, proof = item
    add_card(slide, (left, TOP, width, 4.75))
    add_text(slide, (left + 0.3, TOP + 0.25, 1.5, 0.7), [(code, (40, True, NAVY))])
    pill = add_card(slide, (left + 0.3, TOP + 1.05, 2.7, 0.45), GREEN if confirmed else RED)
    pill.adjustments[0] = 0.5
    verdict = "подтверждена" if confirmed else "не подтверждена"
    write(pill.text_frame, [(f"{mark(confirmed)} {verdict}", PILL)], PP_ALIGN.CENTER)
    add_text(slide, (left + 0.3, TOP + 1.8, width - 0.6, 1.7), [(claim, BODY)])
    add_text(slide, (left + 0.3, TOP + 3.6, width - 0.6, 1.0), [(proof, NOTE)])


def columns(count: int, gap: float = 0.3) -> tuple[list[float], float]:
    """Функция разбиения ширины контента на равные колонки

    Args:
        count (int): Число колонок.
        gap (float): Зазор между колонками в дюймах.

    Returns:
        tuple[list[float], float]: Левые края колонок и ширина колонки.
    """
    width = (CONTENT_W - gap * (count - 1)) / count
    return [MARGIN + i * (width + gap) for i in range(count)], width


def mark(confirmed: bool) -> str:
    """Функция значка вердикта гипотезы

    Args:
        confirmed (bool): Подтверждена ли гипотеза.

    Returns:
        str: Галочка или крестик.
    """
    return "✓" if confirmed else "✗"


def fmt_int(value: int) -> str:
    """Функция форматирования целого числа с неразрывным пробелом между разрядами

    Args:
        value (int): Число.

    Returns:
        str: Число вида «150 000».
    """
    return f"{value:,}".replace(",", "\u00a0")


def blank_slide(prs):
    """Функция добавления пустого слайда

    Args:
        prs: Презентация.

    Returns:
        Новый слайд без плейсхолдеров.
    """
    return prs.slides.add_slide(prs.slide_layouts[6])


def register_notes_master(prs) -> None:
    """Функция регистрации мастера заметок в presentation.xml

    Args:
        prs: Презентация с заметками докладчика.
    """
    # python-pptx создаёт только связь с мастером; без p:notesMasterIdLst Quick Look не открывает файл
    rid = prs.part.relate_to(prs.part.notes_master_part, RT.NOTES_MASTER)
    master_id = OxmlElement("p:notesMasterId")
    master_id.set(qn("r:id"), rid)
    id_list = OxmlElement("p:notesMasterIdLst")
    id_list.append(master_id)
    prs.element.sldMasterIdLst.addnext(id_list)


def collect_facts(metrics: dict) -> dict:
    """Функция сборки фактов для слайдов из metrics.json

    Args:
        metrics (dict): Содержимое metrics.json.

    Returns:
        dict: Метрики плюс финальная и baseline-модели, прирост AUC, FPR gap и вердикты H1–H3.
    """
    results = metrics["results"]
    best = results[metrics["best_model"]]
    base = results["logreg"]
    gaps = [res["fairness"]["max_fpr_gap"] for res in results.values()]
    return {
        **metrics,
        "best": best,
        "base": base,
        "gain": best["auc_roc"] - base["auc_roc"],
        "gap": best["fairness"]["max_fpr_gap"],
        "gap_range": (min(gaps), max(gaps)),
        "verdicts": (
            metrics["hypothesis_h1"]["confirmed"],
            best["auc_roc"] > base["auc_roc"] and best["infer_ms_one"] < SLA_MS,
            best["fairness"]["max_fpr_gap"] < FPR_GAP_TARGET,
        ),
    }


def slide_title(slide: Slide, _facts: dict) -> None:
    """Функция сборки титульного слайда

    Args:
        slide (Slide): Пустой слайд.
        _facts (dict): Факты из metrics.json, здесь не нужны.
    """
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = NAVY
    add_text(
        slide, (1.0, 1.75, 11.3, 0.4), [("ИТОГОВАЯ АТТЕСТАЦИЯ · ИНЖЕНЕР-АРХИТЕКТОР ИИ", (16, True, SKY))]
    )
    add_text(slide, (1.0, 2.2, 11.3, 1.1), [("Credit Scoring", (60, True, WHITE))])
    add_card(slide, (1.0, 3.45, 1.4, 0.08), SKY, MSO_SHAPE.RECTANGLE)
    subtitle = [
        ("Сервис оценки кредитоспособности:", (28, False, WHITE)),
        (f"от CSV до решения быстрее {SLA_MS} мс", (28, False, WHITE)),
    ]
    add_text(slide, (1.0, 3.8, 11.3, 1.2), subtitle)
    add_text(
        slide,
        (1.0, 5.75, 11.3, 0.4),
        [("Вариант В · Банковская сфера · датасет Give Me Some Credit", (18, False, SKY))],
    )
    slide.notes_slide.notes_text_frame.text = (
        "Здравствуйте! Тема — кредитный скоринг, вариант В. За семь минут покажу сервис целиком: "
        "от сырого CSV до решения по заявке быстрее 200 миллисекунд."
    )


def slide_task(slide: Slide, _facts: dict) -> None:
    """Функция сборки слайда «Задача»: что предсказываем и цели ТЗ

    Args:
        slide (Slide): Пустой слайд.
        _facts (dict): Факты из metrics.json, здесь не нужны.
    """
    add_header(slide, "Задача", "Предсказать дефолт и решить: approve / decline")
    statement = [
        ("ЧТО ПРЕДСКАЗЫВАЕМ", CARD_SUB),
        ("Вероятность просрочки 90+ дней в ближайшие 2 года", (24, True, DARK)),
        ("целевая SeriousDlqin2yrs · вероятность ≥ 0.5 → decline", NOTE),
    ]
    write(add_card(slide, (MARGIN, TOP, CONTENT_W, 1.7)).text_frame, statement)
    targets = [
        (f"≥ {AUC_TARGET}", "AUC-ROC — главный критерий ТЗ"),
        (f"< {SLA_MS} мс", "ответ на одного клиента"),
        ("Fairness", "FPR gap по 4 группам возраста + объяснимость"),
    ]
    lefts, width = columns(3)
    for left, (value, label) in zip(lefts, targets):
        add_stat(slide, (left, 3.8, width, 1.95), value, label)
    scope = (
        "Рамки ТЗ: публичный стек (PyPI + Docker Hub) · Docker Compose · тесты > 60% · health/ready-пробы"
    )
    add_text(slide, (MARGIN, 6.1, CONTENT_W, 0.6), [(scope, NOTE)])
    slide.notes_slide.notes_text_frame.text = (
        "Банк получает заявку и должен решить: одобрить или отказать. Модель оценивает вероятность "
        "просрочки 90+ дней в ближайшие два года; от 0.5 и выше — отказ. Цели из ТЗ: AUC не ниже 0.75, "
        "ответ быстрее 200 мс, контроль справедливости по возрасту и объяснимость решений."
    )


def slide_architecture(slide: Slide, _facts: dict) -> None:
    """Функция сборки слайда «Архитектура»: схема и подписи двух контуров

    Args:
        slide (Slide): Пустой слайд.
        _facts (dict): Факты из metrics.json, здесь не нужны.
    """
    add_header(slide, "Архитектура", "Два контура: batch-обучение и online-скоринг")
    pic = slide.shapes.add_picture(str(ARCH), Inches(MARGIN), Inches(TOP), width=Inches(9.1))
    pic.crop_left, pic.crop_top, pic.crop_right, pic.crop_bottom = ARCH_CROP
    left, top, right, bottom = ARCH_CROP
    px_w, px_h = pic.image.size
    pic.height = int(pic.width * px_h * (1 - top - bottom) / (px_w * (1 - left - right)))
    captions = [
        ("Batch · обучение", "CSV → 4 слоя PostgreSQL → Offline FS → обучение → model.joblib"),
        ("Online · скоринг", f"Kafka → consumer → PG + Redis → FastAPI /v1/score быстрее {SLA_MS} мс"),
    ]
    for i, (head, text) in enumerate(captions):
        card = add_card(slide, (10.0, TOP + i * 2.4, SLIDE_W - MARGIN - 10.0, 2.2))
        write(card.text_frame, [(head, (20, True, NAVY)), (text, SMALL)])
    slide.notes_slide.notes_text_frame.text = (
        "Система из двух контуров. Batch: CSV проходит четыре слоя PostgreSQL, попадает в офлайн "
        "Feature Store, на нём обучаем модель и сохраняем model.joblib. Online: события идут через Kafka, "
        "consumer пишет признаки в PostgreSQL и Redis, а FastAPI берёт их из Redis "
        "и отвечает быстрее 200 мс."
    )


def slide_data(slide: Slide, facts: dict) -> None:
    """Функция сборки слайда «Данные»: объём, дисбаланс и слои PostgreSQL

    Args:
        slide (Slide): Пустой слайд.
        facts (dict): Факты из metrics.json.
    """
    total = fmt_int(facts["n_train"] + facts["n_test"])
    add_header(slide, "Данные", f"{total} заявок, дефолтов всего {DEFAULT_SHARE}")
    stats = [
        (total, "заявок · Give Me Some Credit"),
        (DEFAULT_SHARE, "дефолтов → сильный дисбаланс"),
        (str(len(facts["feature_columns"])), "признаков в модели, из них 3 новых"),
    ]
    lefts, width = columns(3)
    for left, (value, label) in zip(lefts, stats):
        add_stat(slide, (left, TOP, width, 1.85), value, label)
    add_text(slide, (MARGIN, 4.0, CONTENT_W, 0.3), [("4 СЛОЯ POSTGRESQL", KICKER)])
    layers = [
        ("raw", "CSV как есть"),
        ("cleaned", "пропуски → медиана / 0, clip выбросов"),
        ("features", "+3: сумма просрочек, доход на иждивенца, флаг загрузки"),
        ("enriched", "+ ключевая ставка ЦБ"),
    ]
    add_flow(slide, (MARGIN, 4.4, CONTENT_W, 1.95), layers)
    slide.notes_slide.notes_text_frame.text = (
        f"Датасет Give Me Some Credit — {total} заявок, дефолтов всего {DEFAULT_SHARE}, поэтому балансируем "
        "классы. Пропуски дохода заполняем медианой, иждивенцев — нулём, выбросы обрезаем. Добавили три "
        "признака, а в слой enriched — ключевую ставку ЦБ."
    )


def slide_hypotheses(slide: Slide, facts: dict) -> None:
    """Функция сборки слайда «Гипотезы»: три карточки с вердиктами

    Args:
        slide (Slide): Пустой слайд.
        facts (dict): Факты из metrics.json.
    """
    best, base, imp = facts["best"], facts["base"], facts["feature_importance"]
    h1, h2, h3 = facts["verdicts"]
    add_header(slide, "Гипотезы", f"Три гипотезы: подтвердились {sum(facts['verdicts'])} из 3")
    items = [
        (
            "H1",
            h1,
            "Просрочки и загрузка лимитов важнее демографии",
            f"ΔAUC: просрочки {imp['total_past_due']:.3f} · лимиты {imp['revolving_util']:.3f} "
            f"· возраст {imp['age']:.3f}",
        ),
        (
            "H2",
            h2,
            f"Бустинг точнее LogReg и быстрее {SLA_MS} мс",
            f"AUC {best['auc_roc']:.4f} vs {base['auc_roc']:.4f} · {best['infer_ms_one']:.0f} мс на клиента",
        ),
        (
            "H3",
            h3,
            f"Балансировка классов даёт FPR gap по возрасту < {FPR_GAP_TARGET}",
            f"Факт: FPR gap {facts['gap']:.2f}",
        ),
    ]
    lefts, width = columns(3)
    for left, item in zip(lefts, items):
        add_hypothesis(slide, left, width, item)
    slide.notes_slide.notes_text_frame.text = (
        "Мы проверяли три гипотезы. Две подтвердились: просрочки и загрузка лимитов важнее демографии, "
        "а бустинг точнее логистической регрессии и укладывается в SLA. Третья — про справедливость "
        "по возрасту — не подтвердилась; дальше покажу доказательства по каждой."
    )


def slide_experiment(slide: Slide, facts: dict) -> None:
    """Функция сборки слайда «Эксперимент»: модели, сплит, критерии выбора и A/B-план

    Args:
        slide (Slide): Пустой слайд.
        facts (dict): Факты из metrics.json.
    """
    add_header(slide, "Эксперимент", "4 модели на одном holdout: от baseline к бустингу")
    models = [
        ("LogReg", "baseline"),
        ("Random Forest", "ансамбль деревьев"),
        ("HistGBM", "градиентный бустинг"),
        ("HistGBM tuned", "RandomizedSearchCV, CV=3"),
    ]
    add_flow(slide, (MARGIN, TOP + 0.1, CONTENT_W, 1.55), models)
    split = f"80/20 со стратификацией — {fmt_int(facts['n_train'])} / {fmt_int(facts['n_test'])}"
    bullets = [
        ("Сплит:", split),
        ("Дисбаланс:", "class_weight=balanced во всех моделях"),
        ("Выбор финала:", "AUC-ROC → задержка → объяснимость"),
        ("A/B-план:", "LogReg v1 против HistGBM tuned на shadow-трафике Kafka"),
    ]
    add_bullets(slide, (MARGIN, 4.0, CONTENT_W, 2.8), bullets)
    slide.notes_slide.notes_text_frame.text = (
        "Сравнили четыре модели: от логистической регрессии как baseline до бустинга с подбором "
        "гиперпараметров. Сплит 80/20 со стратификацией, во всех моделях class_weight=balanced. Финал "
        "выбираем по AUC, затем по задержке и объяснимости. Для выката есть план shadow A/B через Kafka."
    )


def slide_results(slide: Slide, facts: dict) -> None:
    """Функция сборки слайда «Результаты»: таблица моделей и ключевые цифры финала

    Args:
        slide (Slide): Пустой слайд.
        facts (dict): Факты из metrics.json.
    """
    best = facts["best"]
    auc, ms = f"{best['auc_roc']:.4f}", f"{best['infer_ms_one']:.0f} мс"
    title = f"AUC {auc} — порог ТЗ {AUC_TARGET} пройден с запасом"
    add_header(slide, f"Результаты · H2 {mark(facts['verdicts'][1])}", title)
    rows = [["Модель", "AUC-ROC", "Recall", "мс / клиент"]]
    for name, label in MODEL_LABELS.items():
        res = facts["results"][name]
        rows.append([label, f"{res['auc_roc']:.4f}", f"{res['recall']:.2f}", f"{res['infer_ms_one']:.1f}"])
    best_row = list(MODEL_LABELS).index(facts["best_model"]) + 1
    add_table(slide, (MARGIN, TOP + 0.05), rows, [3.4, 1.75, 1.5, 1.95], best_row)
    footnote = (
        f"Holdout 20% = {fmt_int(facts['n_test'])} заявок · Recall — доля пойманных дефолтов при пороге 0.5"
    )
    add_text(slide, (MARGIN, 5.95, 8.6, 0.8), [(footnote, NOTE)])
    side_w = SLIDE_W - MARGIN - 9.55
    add_stat(slide, (9.55, TOP + 0.05, side_w, 1.75), auc, f"AUC-ROC · +{facts['gain']:.3f} к LogReg")
    add_stat(slide, (9.55, TOP + 2.0, side_w, 1.75), ms, f"инференс на клиента · SLA {SLA_MS} мс")
    slide.notes_slide.notes_text_frame.text = (
        f"Лучшая модель — HistGBM после подбора гиперпараметров: AUC {auc} при пороге ТЗ 0.75. "
        f"Один клиент скорится за {ms}; Random Forest медленнее в разы и хуже по AUC. "
        f"Recall {best['recall']:.2f}: при пороге 0.5 модель ловит {best['recall']:.0%} дефолтов."
    )


def slide_importance(slide: Slide, facts: dict) -> None:
    """Функция сборки слайда «Интерпретируемость»: топ-5 признаков по permutation importance

    Args:
        slide (Slide): Пустой слайд.
        facts (dict): Факты из metrics.json.
    """
    imp = facts["feature_importance"]
    ratio = imp["total_past_due"] / imp["age"]
    add_header(
        slide,
        f"Интерпретируемость · H1 {mark(facts['verdicts'][0])}",
        "Решают просрочки и загрузка лимитов, а не возраст",
    )
    top = sorted(imp.items(), key=lambda kv: kv[1], reverse=True)[:5]
    rows = [
        ([(FEATURE_LABELS.get(name, name), BAR_LABEL), (name, CODE)], val, f"{val:.3f}") for name, val in top
    ]
    add_bar_rows(slide, (MARGIN, TOP, 8.7, 4.1), rows, ACCENT, 3.9)
    side_w = SLIDE_W - MARGIN - 9.6
    add_stat(slide, (9.6, TOP, side_w, 2.0), f"×{ratio:.1f}", "просрочки важнее возраста по ΔAUC")
    weak = f"возраст {imp['age']:.3f}, иждивенцы {imp['num_dependents']:.4f}"
    add_text(slide, (9.6, TOP + 2.3, side_w, 1.5), [("Демография слабая:", (18, True, DARK)), (weak, SMALL)])
    method = "Permutation importance на holdout: насколько падает AUC, если перемешать признак"
    add_text(slide, (MARGIN, 6.2, CONTENT_W, 0.5), [(method, NOTE)])
    slide.notes_slide.notes_text_frame.text = (
        "H1 подтверждена. Permutation importance показывает, насколько падает AUC, если перемешать "
        "признак. Сумма просрочек и загрузка лимитов дают основной вклад; возраст весит "
        f"в {ratio:.0f} раз меньше просрочек, а иждивенцы почти не влияют."
    )


def slide_fairness(slide: Slide, facts: dict) -> None:
    """Функция сборки слайда «Fairness»: FPR по возрастным группам и разрыв

    Args:
        slide (Slide): Пустой слайд.
        facts (dict): Факты из metrics.json.
    """
    gap, (low, high) = facts["gap"], facts["gap_range"]
    fpr = facts["best"]["fairness"]["fpr_by_age"]
    title = f"Модель строже к молодым: FPR gap {gap:.2f} при цели {FPR_GAP_TARGET}"
    add_header(slide, f"Fairness · H3 {mark(facts['verdicts'][2])}", title)
    rows = [
        ([(f"{group.replace('-', '–')} лет", BAR_LABEL)], val, f"{val:.0%}") for group, val in fpr.items()
    ]
    add_bar_rows(slide, (MARGIN, TOP, 8.1, 3.4), rows, RED, 1.8)
    add_text(
        slide, (MARGIN, 5.55, 8.1, 0.8), [("FPR — доля надёжных клиентов, которым модель отказала", NOTE)]
    )
    side = (9.0, SLIDE_W - MARGIN - 9.0)
    add_stat(slide, (side[0], TOP, side[1], 1.8), f"{gap:.2f}", f"FPR gap · цель < {FPR_GAP_TARGET}", RED)
    bullets = [
        f"Gap {low:.2f}–{high:.2f} у всех 4 моделей: class_weight не лечит",
        "Дальше: пороги по группам, fairness constraints",
    ]
    add_bullets(slide, (side[0], TOP + 2.1, side[1], 2.6), bullets, SMALL)
    slide.notes_slide.notes_text_frame.text = (
        "H3 не подтвердилась. FPR — доля надёжных клиентов, которым модель отказала: у 18–29 лет это "
        f"{fpr['18-29']:.0%}, у 60+ — {fpr['60+']:.0%}, разрыв {gap:.2f} при цели 0.15. Разрыв есть "
        "у всех четырёх моделей, значит балансировка классов его не лечит — нужны пороги по группам "
        "или fairness-ограничения."
    )


def slide_feature_store(slide: Slide, _facts: dict) -> None:
    """Функция сборки слайда «Feature Store и Streaming»: три хранилища и поток

    Args:
        slide (Slide): Пустой слайд.
        _facts (dict): Факты из metrics.json, здесь не нужны.
    """
    add_header(slide, "Feature Store · Streaming", "Офлайн — PostgreSQL, онлайн — Redis, поток — Kafka")
    blocks = [
        (
            "Offline",
            "PostgreSQL",
            ["Снапшоты признаков для обучения", "SQL-backfill", "snapshot + entity_features"],
        ),
        ("Online", "Redis", ["JSON по entity_id", "Таймаут 50 мс", "Нет ответа → признаки из запроса"]),
        (
            "Streaming",
            "Kafka · credit.events",
            ["Producer с ретраями", "Consumer пишет в PG и Redis", "Commit offset — только после записи"],
        ),
    ]
    lefts, width = columns(3)
    for left, (head, tech, items) in zip(lefts, blocks):
        add_card(slide, (left, TOP, width, 4.75))
        add_text(slide, (left + 0.3, TOP + 0.3, width - 0.6, 0.95), [(head, CARD_TITLE), (tech, CARD_SUB)])
        add_bullets(slide, (left + 0.3, TOP + 1.5, width - 0.6, 3.0), items, SMALL)
    slide.notes_slide.notes_text_frame.text = (
        "Feature Store из двух частей. Офлайн — PostgreSQL: снапшоты признаков для обучения и backfill "
        "одним SQL. Онлайн — Redis с таймаутом 50 мс: если Redis не ответил, берём признаки из запроса. "
        "Обновления идут через Kafka, offset коммитим только после записи в оба хранилища."
    )


def slide_service(slide: Slide, facts: dict) -> None:
    """Функция сборки слайда «Сервис и качество»: API, развёртывание, тесты

    Args:
        slide (Slide): Пустой слайд.
        facts (dict): Факты из metrics.json.
    """
    add_header(slide, "Сервис и качество", f"API быстрее {SLA_MS} мс, покрытие тестами {COVERAGE}")
    ms = f"{facts['best']['infer_ms_one']:.0f} мс"
    add_stat(slide, (MARGIN, TOP, 3.6, 2.2), ms, "инференс модели · smoke e2e 50–80 мс")
    add_stat(slide, (MARGIN, TOP + 2.45, 3.6, 2.2), COVERAGE, f"покрытие · {TESTS_PASSED} теста, порог 60%")
    bullets = [
        ("POST /v1/score", "→ вероятность, решение, latency_ms"),
        ("/healthcheck, /readycheck", "— пробы для оркестратора"),
        ("Pydantic", "= границы обучения → нет train/serve skew"),
        ("Docker Compose:", "postgres · redis · kafka · api + ETL и streaming"),
        ("Публичный стек:", "только PyPI и Docker Hub"),
    ]
    add_bullets(slide, (4.6, TOP + 0.1, SLIDE_W - MARGIN - 4.6, 4.6), bullets)
    slide.notes_slide.notes_text_frame.text = (
        "Сервис — FastAPI: POST /v1/score возвращает вероятность, решение и время ответа; есть healthcheck "
        "и readycheck. Валидация повторяет границы обучения, поэтому нет train/serve skew. Всё поднимается "
        f"одним docker compose; {TESTS_PASSED} теста покрывают {COVERAGE} кода, стек только публичный."
    )


def slide_limits(slide: Slide, facts: dict) -> None:
    """Функция сборки слайда «Ограничения»: пары «ограничение → что дальше»

    Args:
        slide (Slide): Пустой слайд.
        facts (dict): Факты из metrics.json.
    """
    gain = f"+{facts['gain']:.3f}"
    add_header(slide, "Ограничения", "Что не закрыто — и что с этим делать")
    pairs = [
        (
            f"FPR gap {facts['gap']:.2f} по возрасту, age — в признаках",
            "Пороги по группам, fairness-aware post-processing",
        ),
        ("Порог 0.5 не учитывает цену ошибок", "Порог под cost matrix банка"),
        (
            f"Выбор на том же holdout; {gain} AUC к LogReg < критерия выката +{AB_MIN_GAIN}",
            "Shadow A/B через Kafka на свежем трафике",
        ),
        ("key_rate собран, но не входит в признаки модели", "Ретрейн с key_rate, мониторинг дрейфа"),
    ]
    add_text(slide, (MARGIN, TOP, 5.6, 0.3), [("ОГРАНИЧЕНИЕ", KICKER)])
    add_text(slide, (6.85, TOP, 5.88, 0.3), [("ЧТО ДЕЛАЕМ ДАЛЬШЕ", KICKER)])
    for i, (problem, fix) in enumerate(pairs):
        top = TOP + 0.45 + i * 1.12
        write(add_card(slide, (MARGIN, top, 5.6, 0.95), ROSE).text_frame, [(problem, SMALL)])
        add_card(slide, (6.3, top + 0.3, 0.4, 0.35), ACCENT, MSO_SHAPE.RIGHT_ARROW)
        write(add_card(slide, (6.85, top, SLIDE_W - MARGIN - 6.85, 0.95), MINT).text_frame, [(fix, SMALL)])
    slide.notes_slide.notes_text_frame.text = (
        "Честно о том, что не закрыто. Главное — справедливость по возрасту. Порог 0.5 пока не учитывает "
        f"цену ошибок. Прирост к логистической регрессии — {gain} AUC, меньше нашего же критерия выката "
        f"+{AB_MIN_GAIN}, поэтому решение о выкате — за shadow A/B на свежем трафике."
    )


def slide_summary(slide: Slide, facts: dict) -> None:
    """Функция сборки финального слайда: ключевые цифры, демо и вопросы

    Args:
        slide (Slide): Пустой слайд.
        facts (dict): Факты из metrics.json.
    """
    best, verdicts = facts["best"], facts["verdicts"]
    add_header(slide, "Итог · вопросы", "Рабочий сервис скоринга: от CSV до решения по API")
    marks = " · ".join(f"H{i} {mark(ok)}" for i, ok in enumerate(verdicts, start=1))
    stats = [
        (f"{best['auc_roc']:.4f}", f"AUC-ROC · цель ≥ {AUC_TARGET}"),
        (f"{best['infer_ms_one']:.0f} мс", f"инференс · SLA < {SLA_MS} мс"),
        (COVERAGE, "покрытие тестами · порог 60%"),
        (f"{sum(verdicts)} из 3", f"гипотезы: {marks}"),
    ]
    lefts, width = columns(4)
    for left, (value, label) in zip(lefts, stats):
        add_stat(slide, (left, TOP, width, 2.0), value, label)
    demo = add_card(slide, (MARGIN, 4.2, CONTENT_W, 0.85), NAVY)
    write(
        demo.text_frame,
        [("Демо:  docker compose up  →  POST /v1/score", (22, True, WHITE))],
        PP_ALIGN.CENTER,
    )
    add_text(
        slide,
        (MARGIN, 5.5, CONTENT_W, 0.8),
        [("Спасибо! Готов ответить на вопросы", (34, True, NAVY))],
        PP_ALIGN.CENTER,
    )
    slide.notes_slide.notes_text_frame.text = (
        f"Итог: работающий сервис скоринга — AUC {best['auc_roc']:.2f}, ответ за десятки миллисекунд, "
        f"{COVERAGE} покрытия, две гипотезы из трёх подтверждены. Демо — docker compose up и один "
        "POST-запрос. Спасибо, готов ответить на вопросы."
    )


SLIDES = (
    slide_title,
    slide_task,
    slide_architecture,
    slide_data,
    slide_hypotheses,
    slide_experiment,
    slide_results,
    slide_importance,
    slide_fairness,
    slide_feature_store,
    slide_service,
    slide_limits,
    slide_summary,
)


def main() -> None:
    """Функция сборки docs/presentation.pptx из metrics.json и architecture.png"""
    facts = collect_facts(json.loads(METRICS.read_text(encoding="utf-8")))
    prs = Presentation()
    prs.slide_width = Inches(SLIDE_W)
    prs.slide_height = Inches(SLIDE_H)
    for build in SLIDES:
        build(blank_slide(prs), facts)
    total = len(prs.slides)
    for page, slide in enumerate(prs.slides, start=1):
        if page > 1:
            add_footer(slide, page, total)
    register_notes_master(prs)
    # Шаблон python-pptx оставляет type="screen4x3" и при размере 16:9
    prs.element.sldSz.attrib.pop("type", None)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    prs.save(OUT)
    print("wrote", OUT, "slides", total)


if __name__ == "__main__":
    main()
