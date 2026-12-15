"""Модуль простой генерации PDF из markdown без внешних сервисов"""

from __future__ import annotations

from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer


def md_to_flowables(text: str, styles) -> list:
    """Функция разбора markdown в последовательность элементов PDF

    Args:
        text (str): Текст отчёта в markdown
        styles: Словарь стилей абзацев reportlab

    Returns:
        list: Элементы platypus для сборки документа
    """
    story = []
    for raw in text.splitlines():
        line = raw.rstrip()
        if not line:
            story.append(Spacer(1, 0.25 * cm))
            continue
        if line.startswith("# "):
            story.append(Paragraph(line[2:], styles["Title"]))
        elif line.startswith("## "):
            story.append(Paragraph(line[3:], styles["Heading2"]))
        elif line.startswith("### "):
            story.append(Paragraph(line[4:], styles["Heading3"]))
        elif line.startswith("- "):
            story.append(Paragraph(f"• {line[2:]}", styles["Body"]))
        elif line.startswith("|"):
            story.append(Paragraph(line.replace("|", " "), styles["MonoLine"]))
        elif line.startswith("---"):
            story.append(Spacer(1, 0.4 * cm))
        else:
            story.append(Paragraph(line.replace("<", "&lt;").replace(">", "&gt;"), styles["Body"]))
        story.append(Spacer(1, 0.08 * cm))
    return story


def convert(md_path: Path, pdf_path: Path) -> None:
    """Функция записи PDF по файлу markdown

    Args:
        md_path (Path): Путь к исходному markdown
        pdf_path (Path): Путь к создаваемому PDF
    """
    styles = getSampleStyleSheet()
    styles.add(
        ParagraphStyle(
            name="Body",
            parent=styles["Normal"],
            fontSize=10,
            leading=14,
        )
    )
    styles.add(
        ParagraphStyle(
            name="MonoLine",
            parent=styles["Normal"],
            fontName="Courier",
            fontSize=8,
            leading=10,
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
    text = md_path.read_text(encoding="utf-8")
    doc.build(md_to_flowables(text, styles))
    print("wrote", pdf_path)


def main() -> None:
    """Функция сборки docs/report.pdf из docs/report.md"""
    root = Path(__file__).resolve().parents[1] / "docs"
    convert(root / "report.md", root / "report.pdf")


if __name__ == "__main__":
    main()
