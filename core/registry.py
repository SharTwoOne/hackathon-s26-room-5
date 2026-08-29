"""Автозагрузка модулей проверки.

Общего файла-реестра нет намеренно: шесть человек правили бы один список
и дрались бы в каждом PR. Ядро само обходит папку checkers/ и берёт всё,
где лежит checker.py с двумя функциями: matches() и check().
"""
from __future__ import annotations

import importlib
import pkgutil
from pathlib import Path
from typing import Any, Protocol

ROOT = Path(__file__).resolve().parent.parent


class Checker(Protocol):
    NAME: str
    TITLE: str

    def matches(self, inputs: dict[str, str]) -> bool: ...
    def check(self, inputs: dict[str, str]) -> Any: ...


def discover() -> list[Any]:
    """Все модули из checkers/, отсортированные по имени папки."""
    found = []
    pkg_dir = ROOT / "checkers"
    if not pkg_dir.exists():
        return found
    for item in sorted(pkgutil.iter_modules([str(pkg_dir)])):
        name = item.name
        if name.startswith("_"):
            continue
        try:
            mod = importlib.import_module(f"checkers.{name}.checker")
        except ModuleNotFoundError:
            continue
        if hasattr(mod, "matches") and hasattr(mod, "check"):
            found.append(mod)
    return found


def pick(inputs: dict[str, str]) -> list[Any]:
    """Какие модули берутся за этот вход."""
    return [m for m in discover() if m.matches(inputs)]
