"""Модуль простой генерации PDF из markdown без внешних сервисов"""

from __future__ import annotations

import re
from pathlib import Path

import matplotlib
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, Preformatted, SimpleDocTemplate, Spacer, Table, TableStyle

FONT_DIR = Path(matplotlib.get_data_path()) / "fonts" / "ttf"
PAGE_WIDTH = A4[0] - 4 * cm


def register_fonts() -> None:
    """Функция регистрации шрифтов DejaVu с поддержкой кириллицы"""
    pdfmetrics.registerFont(TTFont("DejaVu", str(FONT_DIR / "DejaVuSans.ttf")))
    pdfmetrics.registerFont(TTFont("DejaVu-Bold", str(FONT_DIR / "DejaVuSans-Bold.ttf")))
    pdfmetrics.registerFont(TTFont("DejaVuMono", str(FONT_DIR / "DejaVuSansMono.ttf")))
    pdfmetrics.registerFontFamily("DejaVu", normal="DejaVu", bold="DejaVu-Bold")


def inline(text: str) -> str:
    """Функция перевода разметки внутри строки в теги reportlab

    Args:
        text (str): Строка markdown

    Returns:
        str: Строка с тегами для Paragraph
    """
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    text = re.sub(r"`([^`]+)`", r'<font face="DejaVuMono" size="8.5">\1</font>', text)
    return re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", text)


def build_table(rows: list[str], styles) -> Table:
    """Функция сборки таблицы PDF из строк markdown

    Args:
        rows (list[str]): Строки таблицы, вторая строка с разделителем пропускается
        styles: Словарь стилей абзацев reportlab

    Returns:
        Table: Таблица platypus на всю ширину страницы
    """
    parsed = [[cell.strip() for cell in row.strip().strip("|").split("|")] for row in rows]
    parsed = [parsed[0]] + parsed[2:]
    weights = [max(len(row[i]) for row in parsed) ** 0.5 for i in range(len(parsed[0]))]
    widths = [PAGE_WIDTH * weight / sum(weights) for weight in weights]
    data = [[Paragraph(inline(cell), styles["Cell"]) for cell in row] for row in parsed]
    table = Table(data, colWidths=widths, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E8ECF8")),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#979CB9")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    return table


def md_to_flowables(text: str, styles) -> list:
    """Функция разбора markdown в последовательность элементов PDF

    Args:
        text (str): Текст отчёта в markdown
        styles: Словарь стилей абзацев reportlab

    Returns:
        list: Элементы platypus для сборки документа
    """
    story: list = []
    lines = text.splitlines()
    index = 0
    while index < len(lines):
        line = lines[index].rstrip()
        if line.startswith("```"):
            block = []
            index += 1
            while index < len(lines) and not lines[index].startswith("```"):
                block.append(lines[index])
                index += 1
            story.append(Preformatted("\n".join(block), styles["CodeBlock"]))
            story.append(Spacer(1, 0.2 * cm))
        elif line.startswith("|"):
            rows = []
            while index < len(lines) and lines[index].startswith("|"):
                rows.append(lines[index])
                index += 1
            story.append(build_table(rows, styles))
            story.append(Spacer(1, 0.2 * cm))
            continue
        elif not line:
            story.append(Spacer(1, 0.15 * cm))
        elif line.startswith("# "):
            story.append(Paragraph(inline(line[2:]), styles["Title"]))
        elif line.startswith("## "):
            story.append(Paragraph(inline(line[3:]), styles["Heading2"]))
        elif line.startswith("### "):
            story.append(Paragraph(inline(line[4:]), styles["Heading3"]))
        elif line.startswith("- "):
            story.append(Paragraph("• " + inline(line[2:]), styles["Body"]))
        else:
            story.append(Paragraph(inline(line), styles["Body"]))
        index += 1
    return story


def convert(md_path: Path, pdf_path: Path) -> None:
    """Функция записи PDF по файлу markdown

    Args:
        md_path (Path): Путь к исходному markdown
        pdf_path (Path): Путь к создаваемому PDF
    """
    register_fonts()
    styles = getSampleStyleSheet()
    styles["Title"].fontName = "DejaVu-Bold"
    styles["Heading2"].fontName = "DejaVu-Bold"
    styles["Heading3"].fontName = "DejaVu-Bold"
    styles.add(ParagraphStyle(name="Body", fontName="DejaVu", fontSize=10, leading=14))
    styles.add(ParagraphStyle(name="Cell", fontName="DejaVu", fontSize=8, leading=10.5))
    styles.add(
        ParagraphStyle(
            name="CodeBlock",
            fontName="DejaVuMono",
            fontSize=7.5,
            leading=9.5,
            backColor=colors.HexColor("#F3F4F8"),
            leftIndent=4,
        )
    )
    doc = SimpleDocTemplate(
        str(pdf_path),
        pagesize=A4,
        leftMargin=2 * cm,
        rightMargin=2 * cm,
        topMargin=2 * cm,
        bottomMargin=2 * cm,
    )
    doc.build(md_to_flowables(md_path.read_text(encoding="utf-8"), styles))
    print("wrote", pdf_path)


def main() -> None:
    """Функция сборки docs/report.pdf из docs/report.md"""
    root = Path(__file__).resolve().parents[1] / "docs"
    convert(root / "report.md", root / "report.pdf")


if __name__ == "__main__":
    main()
