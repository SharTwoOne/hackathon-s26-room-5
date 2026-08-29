"""Выгрузка результата проверки в Markdown.

Отчёт нужен не только на экране: его пересылают, прикладывают к задаче,
кладут рядом с артефактом. Поэтому выгрузка держит те же поля, что и экран,
и читается без инструмента - обычным текстом.
"""
from __future__ import annotations

from datetime import datetime


def _fence(text: str) -> str:
    return "```\n" + (text or "").rstrip() + "\n```"


def verdict_of(violations: int, questions: int) -> tuple[str, str]:
    """Короткий вердикт человеческим языком.

    Инструмент не блокирует сдачу и не ставит штамп «годен». Он говорит
    ровно одно: есть ли места, которые надо посмотреть до сдачи.
    """
    if violations:
        return (f"Перед сдачей есть что исправить: {violations} наруш"
                f"{'ение' if violations == 1 else 'ения' if violations < 5 else 'ений'}",
                "Ниже каждое нарушение с точным местом и цитатой. "
                "Решение, править или пропустить, за вами.")
    if questions:
        return (f"Нарушений нет, но {questions} мест"
                f"{'о требует' if questions == 1 else 'а требуют' if questions < 5 else ' требуют'}"
                " вашего решения",
                "Машина не берётся утверждать, что это ошибки: посмотрите глазами.")
    return ("Замечаний нет",
            "Все правила проверены, расхождений не найдено. "
            "Что именно проверено, смотрите в разделе «Проверено и признано нормой».")


def to_markdown(title: str, result: dict, compare: dict | None = None,
                generated: dict | None = None) -> str:
    findings = result.get("findings", [])
    viol = [f for f in findings if f["severity"] == "нарушение"]
    ques = [f for f in findings if f["severity"] == "вопрос"]
    checked = result.get("checked", [])
    notes = result.get("notes", [])
    artifacts = result.get("artifacts", {})
    checkers = ", ".join(c["title"] for c in result.get("checkers", []))

    verdict, explain = verdict_of(len(viol), len(ques))

    out = [f"# Отчёт проверки — {title}", ""]
    out.append(f"## {verdict}")
    out.append("")
    out.append(explain)
    out.append("")
    out.append("| | |")
    out.append("|---|---|")
    out.append(f"| Нарушений | **{len(viol)}** |")
    out.append(f"| Вопросов к человеку | {len(ques)} |")
    out.append(f"| Проверок прошло чисто | {len(checked)} |")
    if notes:
        out.append(f"| Машина не проверяла | {len(notes)} |")
    out.append(f"| Что проверяли | {checkers or '—'} |")
    out.append(f"| Когда | {datetime.now().strftime('%d.%m.%Y в %H:%M')} |")
    out.append("")

    if compare:
        s = compare["score"]
        out += ["## Заложено против найденного", "",
                f"Файл собран генератором{f' (вид: {generated.get(chr(39)+chr(39))})' if False else ''}. "
                f"Заложено дефектов: {s['planted']}, поймано {s['found']}, "
                f"пропущено {s['missed']}. Приманок: {s['baits']}, "
                f"ложных тревог: {s['false_alarms']}.", ""]
        out += ["| Итог | Что заложено | Где |", "|---|---|---|"]
        for p in compare["plan"]:
            out.append(f"| {p['status']} | {p['what']} | строка {p['line']}: `{p['text']}` |")
        if compare["extra"]:
            out += ["", "Находки вне плана:", ""]
            for e in compare["extra"]:
                f = e["finding"]
                tail = f" (приманка: {e['bait_why']})" if e.get("bait_why") else ""
                out.append(f"- **{e['status']}** — {f['what']} · {f['where']}{tail}")
        out.append("")

    for group, head in ((viol, "## Нарушения"), (ques, "## Вопросы — решает человек")):
        if not group:
            continue
        out += [head, ""]
        for f in group:
            out.append(f"### {f['rule_id']} · {f['where']}")
            out.append("")
            out.append(f"{f['what']}")
            out.append("")
            if f.get("quote"):
                out.append(_fence(f["quote"]))
                out.append("")
            out.append(f"*Правило:* {f['rule_text']}")
            if f.get("hint"):
                out.append("")
                out.append(f"*Что сделать:* {f['hint']}")
            out.append("")

    if not viol and not ques:
        out += ["## Нарушений нет", "", "Инструмент прошёл по всем правилам и ничего не нашёл.", ""]

    if checked:
        out += [f"## Проверено и признано нормой — {len(checked)}", ""]
        out += [f"- {c}" for c in checked]
        out.append("")

    if notes:
        out += ["## Машина не проверяла — смотреть глазами", ""]
        out += [f"- {n}" for n in notes]
        out.append("")

    if artifacts:
        out += ["## Файлы на выходе", ""]
        for name, content in artifacts.items():
            out += [f"### {name}", "", _fence(content), ""]

    sources = result.get("sources") or {}
    if sources:
        marks: dict[str, dict[int, str]] = {}
        for f in findings:
            if f.get("file") and f.get("line"):
                marks.setdefault(f["file"], {})[f["line"]] = (
                    "✗" if f["severity"] == "нарушение" else "?")
        out += ["## Инспект — где именно", ""]
        for name, text in sources.items():
            if name not in marks:
                continue
            out += [f"### {name}", "", "```"]
            for i, line in enumerate(text.split("\n"), start=1):
                mark = marks[name].get(i, " ")
                out.append(f"{mark} {i:>3} | {line}")
            out += ["```", ""]

    return "\n".join(out)
