"""Полный отчёт по одному артефакту для итоговой страницы."""
from __future__ import annotations

import html


def _esc(s) -> str:
    return html.escape(str(s or ""))


# что за артефакт проверяли и откуда взялись правила
ARTIFACT_NOTE = {
    "01-спека-по-чеклисту": (
        "Спецификация портала заявок против чеклиста из семи пунктов. "
        "Чеклист лежит рядом с документом и написан человеческим языком."),
    "02-конфиг": (
        "Файл окружения перед выкаткой против четырёх правил безопасности: "
        "секретов в файле нет, не слушаем 0.0.0.0, DEBUG выключен, "
        "у нестандартного порта есть комментарий."),
    "03-детали-и-допуски": (
        "Таблица замеров против таблицы допусков. Правило одно: каждый замер "
        "лежит внутри своего допуска. Допуск бывает несимметричным."),
    "04-обезличивание": (
        "Отчёт по инциденту перед передачей наружу. Здесь инструмент не ищет "
        "нарушения, а выдаёт два файла: обезличенный текст и mapping.json, "
        "которым текст разворачивается обратно."),
    "05-конфиг-платформы-агентов": (
        "Настоящий рабочий конфиг платформы LLM-агентов, выложенный заказчиком. "
        "Своего чеклиста у него не было: правила собраны из его слов на интервью "
        "и впервые записаны как проверки."),
}


def _fold(title: str, body: str) -> str:
    return (f'<details class="fold"><summary>{_esc(title)}</summary>'
            f'<div class="fold-body">{body}</div></details>')


def artifact_block(res: dict) -> str:
    reports = res["reports"]
    findings = [f for r in reports for f in r.findings]
    viol = [f for f in findings if f.severity == "нарушение"]
    ques = [f for f in findings if f.severity == "вопрос"]
    checked = [c for r in reports for c in r.checked]
    notes = [n for r in reports for n in r.notes]
    artifacts = {k: v for r in reports for k, v in r.artifacts.items()}
    got, total = res["score"]

    cards = []
    for f in viol + ques:
        cls = "viol" if f.severity == "нарушение" else "ques"
        quote = f'<pre class="quote">{_esc(f.quote)}</pre>' if f.quote else ""
        hint = f'<div class="hint">→ {_esc(f.hint)}</div>' if f.hint else ""
        cards.append(
            f'<div class="f {cls}"><div class="fh">'
            f'<span class="rid">{_esc(f.rule_id)}</span>'
            f'<span class="where">{_esc(f.where)}</span></div>'
            f'<div class="what">{_esc(f.what)}</div>{quote}'
            f'<div class="rule">правило: {_esc(f.rule_text)}</div>{hint}</div>')
    cards_html = "\n".join(cards) or '<div class="clean">✓ Нарушений и вопросов нет.</div>'

    folds = []
    if checked:
        items = "".join(f'<li><span class="m">✓</span><span>{_esc(c)}</span></li>' for c in checked)
        folds.append(_fold(f"Проверено и признано нормой — {len(checked)}",
                           f'<ul class="ok-list">{items}</ul>'))
    if artifacts:
        body = "".join(f'<div class="art-name">{_esc(n)}</div><pre class="art">{_esc(v)}</pre>'
                       for n, v in artifacts.items())
        folds.append(_fold(f"Файлы на выходе — {len(artifacts)}", body))
    checks = "".join(
        f'<div class="chk {"y" if c["ok"] else "n"}">'
        f'<span class="m">{"✓" if c["ok"] else "✗"}</span><span>{_esc(c["text"])}'
        + (f'<span class="why"> — {_esc(c["why"])}</span>' if c.get("why") else "")
        + "</span></div>"
        for c in res["checks"])
    folds.append(_fold(f"Приёмка — {got} из {total} проверок", checks))
    if notes:
        folds.append(_fold(f"Машина не проверяла — {len(notes)}",
                           "<br>".join(_esc(n) for n in notes)))

    viol_cls = "bad" if viol else "good"
    ques_cls = "warn" if ques else ""
    acc_cls = "good" if res["passed"] else "bad"
    note = ARTIFACT_NOTE.get(res["example"], "")

    return (
        '<article class="art-block">'
        f'<div class="art-head"><h3>{_esc(res["title"])}</h3>'
        f'<div class="files">examples/{_esc(res["example"])} · '
        f'модуль {_esc(", ".join(res["checkers"]))}</div></div>'
        '<div class="stats">'
        f'<div class="stat {viol_cls}"><div class="n">{len(viol)}</div>'
        '<div class="label">нарушений</div></div>'
        f'<div class="stat {ques_cls}"><div class="n">{len(ques)}</div>'
        '<div class="label">вопросов</div></div>'
        f'<div class="stat good"><div class="n">{len(checked)}</div>'
        '<div class="label">чисто</div></div>'
        f'<div class="stat {acc_cls}"><div class="n">{got}/{total}</div>'
        '<div class="label">приёмка</div></div>'
        '</div>'
        f'<div class="art-body"><p class="lead" style="margin-bottom:14px">{_esc(note)}</p>'
        f'{cards_html}</div>'
        + "".join(folds) +
        '</article>')
