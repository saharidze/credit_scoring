"""Модуль проверки выполненных ноутбуков обучения

Ноутбуки в notebooks/ ведутся вручную и хранятся вместе с выводами ячеек.
Скрипт проверяет, что каждый ноутбук выполнен без ошибок.
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NB_DIR = ROOT / "notebooks"


def check(path: Path) -> list[str]:
    """Функция поиска невыполненных ячеек и ошибок в ноутбуке

    Args:
        path (Path): Путь к файлу ноутбука

    Returns:
        list[str]: Описания проблем, пустой список если ноутбук в порядке
    """
    notebook = json.loads(path.read_text(encoding="utf-8"))
    problems = []
    for number, cell in enumerate(notebook["cells"], start=1):
        if cell["cell_type"] != "code":
            continue
        if cell.get("execution_count") is None:
            problems.append(f"ячейка {number} не выполнена")
        if any(output["output_type"] == "error" for output in cell.get("outputs", [])):
            problems.append(f"ячейка {number} завершилась ошибкой")
    return problems


def main() -> None:
    """Функция проверки всех ноутбуков каталога notebooks"""
    failed = False
    for path in sorted(NB_DIR.glob("*.ipynb")):
        problems = check(path)
        failed = failed or bool(problems)
        print(path.name, "ok" if not problems else "; ".join(problems))
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()
