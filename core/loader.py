"""Загрузка артефактов примера с диска."""
from __future__ import annotations

from pathlib import Path

# Что читаем как текст. Всё остальное пропускаем молча.
TEXT_SUFFIXES = {".md", ".txt", ".env", ".csv", ".yaml", ".yml", ".toml",
                 ".json", ".ini", ".cfg", ".conf", ".properties", ""}


def load_inputs(folder: str | Path) -> dict[str, str]:
    """Папка примера -> {имя файла: содержимое}.

    Читает подпапку input/, если она есть, иначе саму папку.
    """
    p = Path(folder)
    if (p / "input").is_dir():
        p = p / "input"
    if not p.is_dir():
        raise FileNotFoundError(f"нет папки {p}")

    inputs: dict[str, str] = {}
    for f in sorted(p.rglob("*")):
        if not f.is_file() or f.name.startswith("."):
            continue
        if f.suffix.lower() not in TEXT_SUFFIXES:
            continue
        try:
            inputs[str(f.relative_to(p))] = f.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
    return inputs


def line_of(text: str, needle: str) -> int:
    """Номер строки (с единицы), где впервые встречается кусок текста. 0 - не нашли."""
    idx = text.find(needle)
    if idx < 0:
        return 0
    return text.count("\n", 0, idx) + 1
