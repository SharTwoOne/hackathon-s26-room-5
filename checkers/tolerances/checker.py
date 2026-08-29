"""Замеры против допусков.

Боль: проверка чертежей перед производством. Ошибка уходит в цех и стоит денег.

Главная ловушка примера: допуск бывает несимметричным (12.00 +0.10/-0.05).
Толщина 11.96 при нижней границе 11.95 - это НЕ брак. Считаем в Decimal,
чтобы 11.96 - 11.95 не превратилось в 0.009999999999999787.
"""
from __future__ import annotations

import csv
import io
from decimal import Decimal, InvalidOperation

from core.model import Finding, Report

NAME = "tolerances"
TITLE = "Замеры против допусков"

MEASURED_HINTS = ("measured", "замер", "факт")
TOLERANCE_HINTS = ("toleran", "допуск", "номинал")


def _pick_file(inputs: dict[str, str], hints: tuple[str, ...]) -> str | None:
    for name in inputs:
        low = name.lower()
        if any(h in low for h in hints):
            return name
    return None


def matches(inputs: dict[str, str]) -> bool:
    csvs = [n for n in inputs if n.lower().endswith(".csv")]
    if len(csvs) < 2:
        return False
    return bool(_pick_file(inputs, MEASURED_HINTS) and _pick_file(inputs, TOLERANCE_HINTS))


def _rows(text: str) -> list[dict[str, str]]:
    return [
        {(k or "").strip(): (v or "").strip() for k, v in row.items()}
        for row in csv.DictReader(io.StringIO(text))
    ]


def _num(value: str) -> Decimal | None:
    try:
        return Decimal(value.replace(",", "."))
    except (InvalidOperation, AttributeError):
        return None


def _fmt(d: Decimal) -> str:
    """Печатаем как в исходнике: без хвостовых нулей, но и без экспоненты."""
    s = format(d.normalize(), "f")
    return s


def check(inputs: dict[str, str]) -> Report:
    rep = Report(checker=NAME)

    m_name = _pick_file(inputs, MEASURED_HINTS)
    t_name = _pick_file(inputs, TOLERANCE_HINTS)
    if not m_name or not t_name:
        rep.notes.append("не нашёл пару файлов: замеры и допуски")
        return rep

    measured = _rows(inputs[m_name])
    tolerances = {}
    for row in _rows(inputs[t_name]):
        key = (row.get("деталь", ""), row.get("параметр", ""))
        tolerances[key] = row

    rule = "Каждый замер лежит внутри допуска: номинал минус допуск_минус … номинал плюс допуск_плюс"

    seen: set[tuple[str, str]] = set()
    for row in measured:
        deталь = row.get("деталь", "")
        param = row.get("параметр", "")
        key = (deталь, param)
        seen.add(key)
        where = f"{deталь} · {param}"

        spec = tolerances.get(key)
        if spec is None:
            rep.findings.append(Finding(
                rule_id="комплектность",
                rule_text="У каждого замера есть строка допуска",
                where=where, quote=f"{deталь},{param},{row.get('значение', '')}",
                what="замер есть, а допуска на него нет - проверить нечем",
                severity="вопрос",
                hint="добавить строку в таблицу допусков или убрать лишний замер",
            ))
            continue

        value = _num(row.get("значение", ""))
        nominal = _num(spec.get("номинал", ""))
        plus = _num(spec.get("допуск_плюс", "0")) or Decimal(0)
        minus = _num(spec.get("допуск_минус", "0")) or Decimal(0)
        if value is None or nominal is None:
            rep.findings.append(Finding(
                rule_id="комплектность", rule_text="Значение и номинал - числа",
                where=where, quote=f"значение={row.get('значение','')} номинал={spec.get('номинал','')}",
                what="значение или номинал не число", severity="вопрос",
            ))
            continue

        low, high = nominal - minus, nominal + plus
        # числа показываем так, как они записаны в таблице заказчика: 25.00, а не 25
        raw_val = row.get("значение", "")
        raw_nom = spec.get("номинал", "")
        raw_plus = spec.get("допуск_плюс", "0")
        raw_minus = spec.get("допуск_минус", "0")
        window = (f"{raw_nom} ± {raw_plus}" if plus == minus
                  else f"{raw_nom} +{raw_plus}/-{raw_minus}")
        rep.checked.append(f"{where}: {raw_val} при {window} (границы {_fmt(low)}…{_fmt(high)})")

        if value > high:
            over = value - high
            rep.findings.append(Finding(
                rule_id="допуск", rule_text=rule, where=where,
                quote=f"{raw_val} при допуске {window}",
                what=f"вне допуска: на {_fmt(over)} выше верхней границы {_fmt(high)}",
                hint="деталь в брак или пересмотреть допуск",
            ))
        elif value < low:
            under = low - value
            rep.findings.append(Finding(
                rule_id="допуск", rule_text=rule, where=where,
                quote=f"{raw_val} при допуске {window}",
                what=f"вне допуска: на {_fmt(under)} ниже нижней границы {_fmt(low)}",
                hint="деталь в брак или пересмотреть допуск",
            ))

    for key, spec in tolerances.items():
        if key in seen:
            continue
        rep.findings.append(Finding(
            rule_id="комплектность", rule_text="Каждый параметр из допусков измерен",
            where=f"{key[0]} · {key[1]}",
            quote=f"номинал {spec.get('номинал', '')}",
            what="параметр в допусках есть, а замера нет - не проверено",
            severity="вопрос", hint="домерить деталь",
        ))

    return rep
