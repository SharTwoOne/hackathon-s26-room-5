"""Общие структуры проверки. Один формат находки на все модули комнаты."""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any

# Что означает severity:
#   нарушение - правило нарушено, факт установлен машиной
#   вопрос    - похоже на нарушение, но машина не уверена; решает человек
#   норма     - проверено и всё в порядке (нужно, чтобы показать охват проверки)
SEVERITIES = ("нарушение", "вопрос", "норма")


@dataclass
class Finding:
    """Одна находка. Заказчик должен пойти править, не переспрашивая."""

    rule_id: str          # "п.3", "правило 1" - как в чеклисте заказчика
    rule_text: str        # текст правила дословно
    where: str            # "app.env:5" или "вал-102 · диаметр_мм"
    quote: str            # цитата из артефакта - то самое место
    what: str             # что не так, одной фразой
    severity: str = "нарушение"
    hint: str = ""        # что сделать, если очевидно

    def __post_init__(self) -> None:
        if self.severity not in SEVERITIES:
            raise ValueError(f"severity должен быть из {SEVERITIES}, пришло {self.severity!r}")

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Report:
    """Результат прогона одного модуля по одному артефакту."""

    checker: str
    findings: list[Finding] = field(default_factory=list)
    artifacts: dict[str, str] = field(default_factory=dict)  # имя файла -> содержимое
    checked: list[str] = field(default_factory=list)         # что модуль успел проверить
    notes: list[str] = field(default_factory=list)

    @property
    def violations(self) -> list[Finding]:
        return [f for f in self.findings if f.severity == "нарушение"]

    @property
    def questions(self) -> list[Finding]:
        return [f for f in self.findings if f.severity == "вопрос"]

    def as_dict(self) -> dict[str, Any]:
        return {
            "checker": self.checker,
            "findings": [f.as_dict() for f in self.findings],
            "artifacts": sorted(self.artifacts),
            "checked": self.checked,
            "notes": self.notes,
        }
