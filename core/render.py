"""Отчёт для человека: терминал и HTML."""
from __future__ import annotations

import html
import json
from datetime import datetime

from core.model import Report

MARK = {"нарушение": "✗", "вопрос": "?", "норма": "✓"}


def to_text(example: str, reports: list[Report]) -> str:
    out = [f"АРТЕФАКТ: {example}", "=" * 72]
    findings = [f for r in reports for f in r.findings]
    viol = [f for f in findings if f.severity == "нарушение"]
    ques = [f for f in findings if f.severity == "вопрос"]

    out.append(f"нарушений: {len(viol)} · вопросов к человеку: {len(ques)}")
    out.append("")
    for group, title in ((viol, "НАРУШЕНИЯ"), (ques, "ВОПРОСЫ — решает человек")):
        if not group:
            continue
        out.append(title)
        for f in group:
            out.append(f"  {MARK[f.severity]} [{f.rule_id}] {f.where}")
            out.append(f"      правило: {f.rule_text}")
            out.append(f"      место:   {f.quote}")
            out.append(f"      что не так: {f.what}")
            if f.hint:
                out.append(f"      что сделать: {f.hint}")
            out.append("")
    checked = [c for r in reports for c in r.checked]
    if checked:
        out.append(f"ПРОВЕРЕНО И В ПОРЯДКЕ ({len(checked)}):")
        out += [f"  ✓ {c}" for c in checked]
    notes = [n for r in reports for n in r.notes]
    if notes:
        out.append("")
        out.append("НЕ ПРОВЕРЕНО МАШИНОЙ — смотреть глазами:")
        out += [f"  · {n}" for n in notes]
    artifacts = {k: v for r in reports for k, v in r.artifacts.items()}
    if artifacts:
        out.append("")
        out.append("ВЫДАННЫЕ ФАЙЛЫ: " + ", ".join(artifacts))
    return "\n".join(out)


def to_json(example: str, reports: list[Report]) -> str:
    return json.dumps({
        "example": example,
        "generated": datetime.now().isoformat(timespec="seconds"),
        "reports": [r.as_dict() for r in reports],
    }, ensure_ascii=False, indent=2)


def _esc(s: str) -> str:
    return html.escape(s or "")


def findings_html(reports: list[Report]) -> str:
    rows = []
    for r in reports:
        for f in r.findings:
            cls = "viol" if f.severity == "нарушение" else "ques"
            rows.append(
                f'<div class="f {cls}"><div class="fh"><span class="rid">{_esc(f.rule_id)}</span>'
                f'<span class="where">{_esc(f.where)}</span></div>'
                f'<div class="what">{_esc(f.what)}</div>'
                f'<pre class="quote">{_esc(f.quote)}</pre>'
                f'<div class="rule">правило: {_esc(f.rule_text)}</div>'
                + (f'<div class="hint">→ {_esc(f.hint)}</div>' if f.hint else "")
                + "</div>")
    return "\n".join(rows) or '<div class="empty">нарушений не найдено</div>'
