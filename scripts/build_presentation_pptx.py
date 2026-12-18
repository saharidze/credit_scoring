"""Модуль сборки презентации защиты по шаблону Университета Иннополис (docs/template.pptx)"""

from __future__ import annotations

import io
import json
import re
from pathlib import Path

from PIL import Image, ImageDraw
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.dml import MSO_LINE_DASH_STYLE
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE, MSO_SHAPE_TYPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "presentation.pptx"
TEMPLATE = ROOT / "docs" / "template.pptx"
METRICS = ROOT / "data" / "processed" / "metrics.json"
SPEAKER_NOTES = ROOT / "docs" / "speaker_notes.md"

TEXT = RGBColor(0x26, 0x25, 0x25)
GRAY = RGBColor(0xE7, 0xE9, 0xF1)
STRIPE = RGBColor(0xF4, 0xF5, 0xF9)
MUTED = RGBColor(0x97, 0x9C, 0xB9)
BLUE = RGBColor(0x20, 0x8F, 0xEB)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
FONT = "Calibri"

CORNER = 0.3
LEFT = 0.62
FULL_W = 18.76
AUC_TARGET = 0.75
SLA_MS = 200
FPR_GAP_TARGET = 0.15
COVERAGE = "90%"
TESTS_PASSED = 153
COMPOSE_SERVICES = 7
AUTHOR = "Егор Красников"
TABLE_ROW_H = 0.9

FEATURE_LABELS = {
    "total_past_due": "Просрочки, всего",
    "revolving_util": "Загрузка кредитных лимитов",
    "age": "Возраст",
    "num_open_loans": "Открытые кредиты",
    "real_estate_loans": "Кредиты под недвижимость",
    "debt_ratio": "Долговая нагрузка",
    "monthly_income": "Месячный доход",
    "times_90_late": "Просрочки 90+ дней",
    "past_due_60_89": "Просрочки 60-89 дней",
    "past_due_30_59": "Просрочки 30-59 дней",
    "num_dependents": "Иждивенцы",
    "high_util_flag": "Высокая загрузка лимитов",
    "income_per_dependent": "Доход на иждивенца",
}
MODEL_LABELS = {
    "logreg": "Logistic Regression",
    "random_forest": "Random Forest",
    "hist_gbm": "HistGradientBoosting",
    "hist_gbm_tuned": "HistGradientBoosting (tuned)",
}
FIGURES = ROOT / "docs" / "figures"


def set_run(run, size: float, color=TEXT, bold: bool = False) -> None:
    """Функция оформления шрифта текстового фрагмента

    Args:
        run: Текстовый фрагмент python-pptx
        size (float): Размер шрифта в пунктах
        color: Цвет текста
        bold (bool): Признак жирного начертания
    """
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = color
    run.font.name = FONT


def set_bg(slide, color) -> None:
    """Функция заливки фона слайда

    Args:
        slide: Слайд презентации
        color: Цвет фона
    """
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


def add_text(
    slide,
    lines: list[str],
    left: float,
    top: float,
    width: float,
    height: float,
    size: float = 22,
    color=TEXT,
    bold: bool = False,
    align=PP_ALIGN.LEFT,
    anchor=MSO_ANCHOR.TOP,
    spacing: float = 1.25,
    after: float = 0,
):
    """Функция добавления текстового блока на слайд

    Args:
        slide: Слайд презентации
        lines (list[str]): Строки текста блока
        left (float): Отступ слева, дюймы
        top (float): Отступ сверху, дюймы
        width (float): Ширина блока, дюймы
        height (float): Высота блока, дюймы
        size (float): Размер шрифта в пунктах
        color: Цвет текста
        bold (bool): Признак жирного начертания
        align: Выравнивание абзаца по горизонтали
        anchor: Вертикальная привязка текста
        spacing (float): Межстрочный интервал
        after (float): Отступ после абзаца в пунктах

    Returns:
        object: Текстовый фрейм добавленного блока
    """
    box = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = box.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.line_spacing = spacing
        p.space_after = Pt(after)
        set_run(p.add_run(), size, color=color, bold=bold)
        p.runs[0].text = line
    return tf


def add_card(slide, left: float, top: float, width: float, height: float, fill=GRAY):
    """Функция добавления скруглённой карточки на слайд

    Args:
        slide: Слайд презентации
        left (float): Отступ слева, дюймы
        top (float): Отступ сверху, дюймы
        width (float): Ширина карточки, дюймы
        height (float): Высота карточки, дюймы
        fill: Цвет заливки

    Returns:
        object: Фигура карточки
    """
    shape = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE,
        Inches(left),
        Inches(top),
        Inches(width),
        Inches(height),
    )
    shape.adjustments[0] = min(0.5, CORNER / min(width, height))
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill
    shape.line.fill.background()
    shape.shadow.inherit = False
    return shape


def add_header(slide, title: str, page: int, logo: bytes) -> None:
    """Функция шапки слайда с заголовком, логотипом и номером

    Args:
        slide: Слайд презентации
        title (str): Заголовок слайда
        page (int): Номер слайда
        logo (bytes): Байты изображения логотипа
    """
    add_text(slide, [title.upper()], LEFT, 0.62, 16.9, 1.0, size=30, bold=True, spacing=1.12)
    slide.shapes.add_picture(io.BytesIO(logo), Inches(18.03), Inches(0.19), Inches(1.33), Inches(1.33))
    add_text(
        slide,
        [str(page)],
        18.9,
        10.72,
        0.85,
        0.3,
        size=13.5,
        color=RGBColor(0, 0, 0),
        align=PP_ALIGN.RIGHT,
    )


def content_slide(prs, title: str, page: int, logo: bytes, bg=WHITE):
    """Функция создания контентного слайда с шапкой

    Args:
        prs: Презентация
        title (str): Заголовок слайда
        page (int): Номер слайда
        logo (bytes): Байты изображения логотипа
        bg: Цвет фона

    Returns:
        object: Новый слайд
    """
    slide = prs.slides.add_slide(prs.slide_layouts[0])
    set_bg(slide, bg)
    add_header(slide, title, page, logo)
    return slide


def add_bullets(slide, lines: list[str], top: float) -> None:
    """Функция маркированного списка на карточке

    Args:
        slide: Слайд презентации
        lines (list[str]): Пункты списка
        top (float): Отступ списка сверху, дюймы
    """
    height = 1.1 + 0.85 * len(lines)
    add_card(slide, LEFT, top, FULL_W, height)
    tf = add_text(
        slide,
        lines,
        LEFT + 0.5,
        top,
        FULL_W - 1.0,
        height,
        size=28,
        anchor=MSO_ANCHOR.MIDDLE,
        after=14,
    )
    for p in tf.paragraphs:
        p_pr = p._p.get_or_add_pPr()  # pylint: disable=protected-access
        p_pr.set("marL", str(Inches(0.45)))
        p_pr.set("indent", str(-Inches(0.45)))
        bullet_font = OxmlElement("a:buFont")
        bullet_font.set("typeface", FONT)
        p_pr.append(bullet_font)
        bullet = OxmlElement("a:buChar")
        bullet.set("char", "•")
        p_pr.append(bullet)


def add_kpi(
    slide,
    value: str,
    label: str,
    left: float,
    top: float,
) -> None:
    """Функция пары «значение и подпись» на слайде

    Args:
        slide: Слайд презентации
        value (str): Крупное значение
        label (str): Подпись под значением
        left (float): Отступ слева, дюймы
        top (float): Отступ сверху, дюймы
    """
    add_text(
        slide,
        [value],
        left,
        top,
        5.6,
        1.0,
        size=56,
        color=BLUE,
        anchor=MSO_ANCHOR.BOTTOM,
        spacing=1.0,
    )
    add_text(slide, [label], left, top + 1.15, 5.6, 0.7, size=18, color=MUTED)


def add_table(
    slide,
    rows: list[list[str]],
    left: float,
    top: float,
    col_widths: list[float],
    row_h: float = 0.85,
    accent_row: int | None = None,
) -> None:
    """Функция таблицы на слайде

    Args:
        slide: Слайд презентации
        rows (list[list[str]]): Строки ячеек, первая строка — заголовок
        left (float): Отступ слева, дюймы
        top (float): Отступ сверху, дюймы
        col_widths (list[float]): Ширины колонок, дюймы
        row_h (float): Высота строки, дюймы
        accent_row (int | None): Номер строки, выделенной цветом
    """
    table = slide.shapes.add_table(
        len(rows),
        len(rows[0]),
        Inches(left),
        Inches(top),
        Inches(sum(col_widths)),
        Inches(row_h * len(rows)),
    ).table
    for column, col_width in zip(table.columns, col_widths):
        column.width = Inches(col_width)
    for r, row in enumerate(rows):
        table.rows[r].height = Inches(row_h)
        for c, val in enumerate(row):
            cell = table.cell(r, c)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.margin_left = cell.margin_right = Inches(0.2)
            cell.text = val
            for run in cell.text_frame.paragraphs[0].runs:
                set_run(run, 20, color=BLUE if r == accent_row else TEXT, bold=r == 0)
            cell.fill.solid()
            cell.fill.fore_color.rgb = GRAY if r == 0 else (STRIPE if r % 2 == 0 else WHITE)


def flow_box(
    slide,
    text: str,
    left: float,
    top: float,
    width: float,
    height: float,
    dashed: bool = False,
) -> None:
    """Функция блока схемы с текстом по центру

    Args:
        slide: Слайд презентации
        text (str): Текст блока, строки разделены переводом строки
        left (float): Отступ слева, дюймы
        top (float): Отступ сверху, дюймы
        width (float): Ширина блока, дюймы
        height (float): Высота блока, дюймы
        dashed (bool): Признак блока вне Docker Compose: белый с пунктирной рамкой
    """
    card = add_card(slide, left, top, width, height, fill=WHITE if dashed else GRAY)
    if dashed:
        card.line.color.rgb = MUTED
        card.line.width = Pt(2.5)
        card.line.dash_style = MSO_LINE_DASH_STYLE.DASH
    add_text(
        slide,
        text.split("\n"),
        left,
        top,
        width,
        height,
        size=22,
        bold=True,
        align=PP_ALIGN.CENTER,
        anchor=MSO_ANCHOR.MIDDLE,
        spacing=1.1,
    )


def arrow(slide, x1: float, y1: float, x2: float, y2: float) -> None:
    """Функция стрелки между блоками схемы

    Args:
        slide: Слайд презентации
        x1 (float): Начало стрелки по горизонтали, дюймы
        y1 (float): Начало стрелки по вертикали, дюймы
        x2 (float): Конец стрелки по горизонтали, дюймы
        y2 (float): Конец стрелки по вертикали, дюймы
    """
    connector = slide.shapes.add_connector(
        MSO_CONNECTOR.STRAIGHT,
        Inches(x1),
        Inches(y1),
        Inches(x2),
        Inches(y2),
    )
    connector.line.color.rgb = MUTED
    connector.line.width = Pt(2.5)
    tail = OxmlElement("a:tailEnd")
    tail.set("type", "triangle")
    connector.line._get_or_add_ln().append(tail)  # pylint: disable=protected-access


def flow_row(slide, title: str, labels: list[str], top: float) -> None:
    """Функция ряда блоков схемы со стрелками

    Args:
        slide: Слайд презентации
        title (str): Подпись ряда
        labels (list[str]): Подписи блоков слева направо
        top (float): Отступ ряда сверху, дюймы
    """
    width, height, step = 3.5, 1.7, 4.1
    add_text(slide, [title.upper()], LEFT, top, 2.4, height, size=18, color=MUTED, anchor=MSO_ANCHOR.MIDDLE)
    lefts = [3.0 + i * step for i in range(len(labels))]
    for i, (left, label) in enumerate(zip(lefts, labels)):
        flow_box(slide, label, left, top, width, height)
        if i < len(labels) - 1:
            arrow(slide, left + width + 0.08, top + height / 2, lefts[i + 1] - 0.08, top + height / 2)


def numbered_card(slide, number: int, left: float, top: float, width: float, height: float) -> None:
    """Функция карточки с номером слева

    Args:
        slide: Слайд презентации
        number (int): Номер карточки
        left (float): Отступ слева, дюймы
        top (float): Отступ сверху, дюймы
        width (float): Ширина карточки, дюймы
        height (float): Высота карточки, дюймы
    """
    add_card(slide, left, top, width, height, fill=WHITE)
    side = 1.4
    add_card(slide, left + 0.25, top + (height - side) / 2, side, side)
    add_text(
        slide,
        [str(number)],
        left + 0.25,
        top + (height - side) / 2,
        side,
        side,
        size=54,
        color=MUTED,
        align=PP_ALIGN.CENTER,
        anchor=MSO_ANCHOR.MIDDLE,
        spacing=1.0,
    )


def numbered_rows(slide, rows: list[tuple[str, str]]) -> None:
    """Функция пар «тезис и вывод» в нумерованных карточках

    Args:
        slide: Слайд презентации
        rows (list[tuple[str, str]]): Пары левой и правой подписи
    """
    for i, (left_text, right_text) in enumerate(rows):
        top = 1.9 + i * 2.2
        numbered_card(slide, i + 1, LEFT, top, FULL_W, 1.95)
        add_text(slide, [left_text], 2.6, top, 8.4, 1.95, size=22, anchor=MSO_ANCHOR.MIDDLE)
        add_text(slide, [right_text], 11.4, top, 7.6, 1.95, size=22, color=BLUE, anchor=MSO_ANCHOR.MIDDLE)


def photo_slide(prs, card_fill, lines: list[str], size: float, photo: bytes, comment: list[str]) -> None:
    """Функция слайда с текстом слева и фото справа

    Args:
        prs: Презентация
        card_fill: Цвет карточки с текстом
        lines (list[str]): Строки заголовка
        size (float): Размер шрифта заголовка в пунктах
        photo (bytes): Байты фотографии
        comment (list[str]): Строки подписи под заголовком
    """
    slide = prs.slides.add_slide(prs.slide_layouts[0])
    set_bg(slide, WHITE if card_fill == GRAY else GRAY)
    add_card(slide, LEFT, 0.62, 9.23, 10.0, fill=card_fill)
    title_h = 1.0 * len(lines) + 0.2
    title_top = 9.6 - title_h - (0.35 * len(comment) + 0.3 if comment else 0)
    add_text(slide, lines, 1.28, title_top, 8.0, title_h, size=size, bold=True, spacing=1.05)
    if comment:
        add_text(slide, comment, 1.28, 9.6 - 0.35 * len(comment) - 0.1, 8.0, 1.2, size=20, spacing=1.2)
    slide.shapes.add_picture(io.BytesIO(photo), Inches(10.17), Inches(0.62), Inches(9.23), Inches(10.0))


def template_images(prs) -> tuple[bytes, bytes]:
    """Функция извлечения фото титула и логотипа из слайдов шаблона

    Args:
        prs (Presentation): Презентация, открытая из шаблона

    Returns:
        tuple[bytes, bytes]: Фото титульного слайда и логотип
    """
    pictures = [shape for shape in prs.slides[1].shapes if shape.shape_type == MSO_SHAPE_TYPE.PICTURE]
    title_pictures = [shape for shape in prs.slides[0].shapes if shape.shape_type == MSO_SHAPE_TYPE.PICTURE]
    logo = Image.open(io.BytesIO(pictures[0].image.blob)).convert("RGBA")
    mask = Image.new("L", logo.size, 0)
    ImageDraw.Draw(mask).ellipse((0, 0, logo.width - 1, logo.height - 1), fill=255)
    logo.putalpha(mask)
    out = io.BytesIO()
    logo.save(out, format="PNG")
    return title_pictures[0].image.blob, out.getvalue()


def drop_template_slides(prs) -> None:
    """Функция удаления слайдов шаблона из презентации

    Args:
        prs: Презентация, открытая из шаблона
    """
    sld_ids = prs.slides._sldIdLst  # pylint: disable=protected-access
    for sld_id in list(sld_ids):
        prs.part.drop_rel(sld_id.rId)
        sld_ids.remove(sld_id)


def add_notes(slide, text: str) -> None:
    """Функция записи заметок докладчика на слайд

    Args:
        slide: Слайд презентации
        text (str): Текст заметок
    """
    slide.notes_slide.notes_text_frame.text = text


def load_speaker_notes() -> list[str]:
    """Функция чтения текста доклада по слайдам из speaker_notes.md

    Returns:
        list[str]: Тексты секций «## Слайд N» по порядку слайдов, сноски в виде [N]
    """
    sections = SPEAKER_NOTES.read_text(encoding="utf-8").split("\n## ")[1:]
    notes = [re.sub(r"^###### (\d+)\n", r"[\1] ", s.split("\n", 1)[1].strip(), flags=re.M) for s in sections]
    return [re.sub(r"\[\[(\d+)\]\]\(#\d+\)", r"[\1]", note) for note in notes]


def num(value: float, digits: int = 2) -> str:
    """Функция формата числа с запятой в качестве разделителя

    Args:
        value (float): Число
        digits (int): Число знаков после запятой

    Returns:
        str: Число с десятичной запятой
    """
    return f"{value:.{digits}f}".replace(".", ",")


def pct(value: float) -> str:
    """Функция формата доли в процентах

    Args:
        value (float): Доля от 0 до 1

    Returns:
        str: Проценты без дробной части
    """
    return f"{value:.0%}"


def thousands(value: int) -> str:
    """Функция формата целого числа с пробелом между разрядами

    Args:
        value (int): Целое число

    Returns:
        str: Число с группами по три цифры
    """
    return f"{value:,}".replace(",", " ")


def collect_facts(metrics: dict) -> dict:
    """Функция сборки фактов для слайдов из metrics.json

    Args:
        metrics (dict): Метрики обученных моделей

    Returns:
        dict: Метрики, лучшая модель, калибровка и вердикты гипотез
    """
    results = metrics["results"]
    best = results[metrics["best_model"]]
    base = results["logreg"]
    cal = best["fairness_calibrated"]
    return {
        **metrics,
        "best": best,
        "base": base,
        "cal": cal,
        "gap": best["fairness"]["max_fpr_gap"],
        "gap_cal": cal["max_fpr_gap"],
        "verdicts": (
            metrics["hypothesis_h1"]["confirmed"],
            best["auc_roc"] > base["auc_roc"] and best["infer_ms_one"] < SLA_MS,
            cal["max_fpr_gap"] < FPR_GAP_TARGET,
        ),
    }


def main() -> None:
    """Функция сборки презентации защиты из шаблона и метрик"""
    facts = collect_facts(json.loads(METRICS.read_text(encoding="utf-8")))
    best, cal, imp = facts["best"], facts["cal"], facts["feature_importance"]
    if not all(facts["verdicts"]):
        raise ValueError("Не все гипотезы подтверждены: выводы на слайдах 7-9 устарели")
    ratio = imp["total_past_due"] / imp["age"]
    ms = f"{best['infer_ms_one']:.0f} мс"

    prs = Presentation(str(TEMPLATE))
    photo, logo = template_images(prs)
    drop_template_slides(prs)

    # 1 Титул
    photo_slide(
        prs,
        WHITE,
        ["КРЕДИТНЫЙ", "СКОРИНГ"],
        60,
        photo,
        [AUTHOR, "Итоговая аттестация, вариант В", "Инженер-архитектор в сфере ИИ"],
    )

    # 2 Задача
    s = content_slide(prs, "Требования к модели из задания", 2, logo, bg=GRAY)
    requirements = [
        (
            f"AUC-ROC не ниже {num(AUC_TARGET)}",
            f"Проверяем на отложенных {thousands(facts['n_test'])} заёмщиках",
        ),
        ("Модель интерпретируема", "Важность признаков и SHAP показывают, что повлияло на решение"),
        (
            "Нет дискриминации по защищённым признакам",
            "В датасете есть возраст, сравниваем отказы по группам",
        ),
        (f"Время ответа меньше {SLA_MS} мс", "Замеряем время модели на одного клиента"),
    ]
    numbered_rows(s, requirements)

    # 3 Архитектура
    s = content_slide(prs, "Две части: обучение модели и работа с заявками", 3, logo)
    flow_row(s, "Обучение", ["CSV-файл", "Postgres\n4 слоя", "Обучение\nмодели", "Файл\nмодели"], 2.0)
    flow_row(s, "Заявки", ["Kafka\nданные клиентов", "Postgres\nи Redis", "API", "Решение"], 4.3)
    add_bullets(
        s,
        [
            "Слои в Postgres: сырые данные, очищенные, признаки, внешние данные",
            "Сообщение из Kafka считается обработанным после записи в Postgres и Redis",
            "Если Redis не ответил за 50 мс, API берёт данные из самого запроса",
        ],
        6.5,
    )

    # 4 Данные
    n_total = facts["n_train"] + facts["n_test"]
    s = content_slide(prs, f"Give Me Some Credit: {thousands(n_total)} заёмщиков", 4, logo)
    add_kpi(s, thousands(n_total), "заёмщиков", LEFT, 2.0)
    add_kpi(s, "6,7%", "была серьёзная просрочка", 7.0, 2.0)
    add_kpi(s, str(len(facts["feature_columns"])), "признаков в модели", 13.4, 2.0)
    add_bullets(
        s,
        [
            f"{thousands(facts['n_train'])} на обучение, {thousands(facts['n_test'])} на проверку",
            "Пропуски дохода заполнены медианой, иждивенцев нулём",
            "Выбросы обрезаны, API проверяет те же границы",
            "Новые признаки: общее число просрочек, доход на иждивенца, высокая загрузка лимитов",
        ],
        4.4,
    )

    # 5 Гипотезы
    s = content_slide(prs, "Гипотезы", 5, logo, bg=GRAY)
    hypotheses = [
        (
            "Просрочки и загрузка лимитов важнее возраста",
            "Перемешиваем признак, смотрим падение AUC",
        ),
        (
            "HistGradientBoosting точнее Logistic Regression",
            "Сравниваем AUC на отложенных заёмщиках",
        ),
        (
            f"Разница в доле отказов надёжным заёмщикам между возрастами меньше {num(FPR_GAP_TARGET)}",
            "Считаем ложные отказы в каждой возрастной группе",
        ),
    ]
    numbered_rows(s, hypotheses)

    # 6 Эксперимент
    s = content_slide(prs, "Четыре модели на одних и тех же данных", 6, logo)
    labels = [
        "Logistic\nRegression",
        "Random\nForest",
        "HistGradientBoosting",
        "HistGradientBoosting\n(tuned)",
    ]
    for i, label in enumerate(labels):
        flow_box(s, label, LEFT + i * 4.79, 2.0, 4.4, 1.7)
    add_bullets(
        s,
        [
            f"Все проверены на одних и тех же {thousands(facts['n_test'])} заёмщиках",
            "Выбор: сначала AUC, потом скорость, потом интерпретируемость",
            "Logistic Regression взята как базовая модель для сравнения",
        ],
        4.4,
    )

    # 7 Результаты
    s = content_slide(
        prs, f"Лучшая модель: AUC {num(best['auc_roc'])} при требовании {num(AUC_TARGET)}", 7, logo
    )
    rows = [["Модель", "AUC", "Найдено дефолтов", "Мс на клиента"]]
    for name, label in MODEL_LABELS.items():
        r = facts["results"][name]
        rows.append([label, num(r["auc_roc"], 3), pct(r["recall"]), f"{r['infer_ms_one']:.0f}"])
    add_table(s, rows, LEFT, 2.0, [5.2, 1.5, 2.9, 2.0], row_h=TABLE_ROW_H, accent_row=len(rows) - 1)
    s.shapes.add_picture(str(FIGURES / "roc.png"), Inches(12.6), Inches(1.75), width=Inches(6.8))

    # 8 Важность признаков
    s = content_slide(prs, f"Просрочки важнее возраста в {ratio:.0f} раз", 8, logo)
    s.shapes.add_picture(str(FIGURES / "importance.png"), Inches(LEFT), Inches(1.9), width=Inches(FULL_W))

    # 9 Возраст
    s = content_slide(
        prs,
        f"Пороги по возрасту снизили разницу с {num(facts['gap'])} до {num(facts['gap_cal'])}",
        9,
        logo,
    )
    s.shapes.add_picture(str(FIGURES / "fpr_by_age.png"), Inches(LEFT), Inches(1.9), width=Inches(FULL_W))
    add_bullets(
        s,
        [
            "Пороги подобраны на обучающей части, проверены на отложенной",
            "Молодым надёжным заёмщикам стали отказывать реже, старшим чаще",
            f"Найдено дефолтов: {pct(cal['recall'])} вместо {pct(best['recall'])}, AUC не изменился",
        ],
        6.8,
    )

    # 10 Архитектура
    s = content_slide(prs, "Архитектура сервиса", 10, logo)
    cols = [LEFT + i * 3.85 for i in range(5)]
    tops = [2.1, 4.9, 7.7]
    box_w, box_h, pad = 3.3, 1.7, 0.08
    blocks = [
        ("Клиент\nзаявка", 0, 1),
        ("API\nFastAPI", 1, 1),
        ("Redis\nпризнаки клиентов", 2, 0),
        ("Postgres\n4 слоя данных", 2, 1),
        ("Файл модели\nmodel.joblib", 2, 2),
        ("Consumer", 3, 0),
        ("ETL", 3, 1),
        ("Обучение\nмодели", 3, 2, True),
        ("Kafka", 4, 0),
        ("Producer", 4, 1),
    ]
    for text, col, row, *dashed in blocks:
        flow_box(s, text, cols[col], tops[row], box_w, box_h, dashed=bool(dashed))
    add_text(
        s,
        ["Пунктиром: запускается", "отдельно, не в Docker Compose"],
        cols[0],
        tops[2],
        box_w + 0.4,
        box_h,
        size=18,
        color=MUTED,
        anchor=MSO_ANCHOR.MIDDLE,
    )
    right = [x + box_w + pad for x in cols]
    left = [x - pad for x in cols]
    mid = [y + box_h / 2 for y in tops]
    links = [
        (right[0], mid[1], left[1], mid[1]),
        (right[1], mid[1] - 0.5, left[2], mid[0]),
        (right[1], mid[1], left[2], mid[1]),
        (right[1], mid[1] + 0.5, left[2], mid[2]),
        (left[4], mid[0], right[3], mid[0]),
        (left[3], mid[0], right[2], mid[0]),
        (left[3], mid[0] + 0.5, right[2], mid[1] - 0.5),
        (cols[4] + box_w / 2, tops[1] - pad, cols[4] + box_w / 2, tops[0] + box_h + pad),
        (left[3], mid[1], right[2], mid[1]),
        (right[2], mid[1] + 0.5, left[3], mid[2] - 0.5),
        (left[3], mid[2], right[2], mid[2]),
    ]
    for x1, y1, x2, y2 in links:
        arrow(s, x1, y1, x2, y2)

    # 11 Сервис
    s = content_slide(prs, "Сервис запускается одной командой docker compose up", 11, logo)
    add_kpi(s, str(TESTS_PASSED), "тестов", LEFT, 2.0)
    add_kpi(s, COVERAGE, "кода покрыто тестами", 7.0, 2.0)
    add_kpi(s, str(COMPOSE_SERVICES), "сервисов в Docker Compose", 13.4, 2.0)
    add_bullets(
        s,
        [
            "API на FastAPI: на заявку возвращает вероятность дефолта и решение",
            "Неверные входные данные отклоняются с ошибкой 422",
            "Есть проверки, что сервис жив и готов к работе",
        ],
        4.4,
    )

    # 12 Итоги
    s = content_slide(prs, "Требования задания выполнены", 12, logo)
    rows = [
        ["Требование", "Результат"],
        [f"AUC-ROC не ниже {num(AUC_TARGET)}", f"AUC {num(best['auc_roc'])}"],
        ["Модель интерпретируема", "Важность признаков и SHAP"],
        [
            "Нет дискриминации по возрасту",
            f"Разница отказов {num(facts['gap_cal'])} при цели {num(FPR_GAP_TARGET)}",
        ],
        [f"Время ответа меньше {SLA_MS} мс", f"{ms} на клиента"],
    ]
    add_table(s, rows, LEFT, 2.0, [8.0, 10.76], row_h=TABLE_ROW_H)

    # 13 Развитие
    s = content_slide(prs, "Дальнейшее развитие", 13, logo, bg=GRAY)
    pairs = [
        ("Подобрать веса классов", "Сейчас balanced, подобрать по потерям банка"),
        ("Расширить подбор гиперпараметров", "Сейчас 8 вариантов и 3 фолда"),
        ("Попробовать LightGBM и CatBoost", "Другие реализации бустинга"),
        ("Сравнить модели на новых заявках", "API уже считает обе модели"),
    ]
    numbered_rows(s, pairs)

    # 14 Спасибо
    photo_slide(prs, GRAY, ["СПАСИБО", "ЗА ВНИМАНИЕ!"], 60, photo, [])

    notes = load_speaker_notes()
    if len(notes) != len(prs.slides):
        raise ValueError(f"speaker_notes.md: {len(notes)} секций, слайдов {len(prs.slides)}")
    for slide, text in zip(prs.slides, notes):
        add_notes(slide, text)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    prs.save(OUT)
    print("wrote", OUT, "slides", len(prs.slides))


if __name__ == "__main__":
    main()
