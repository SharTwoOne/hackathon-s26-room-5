"""Приёмка: сверка отчёта с ожиданиями заказчика.

expected.md написан для человека и сверяется по смыслу. Здесь тот же смысл
записан машинно, чтобы «прошло N из M» считалось само и одинаково у всех.
"""
from __future__ import annotations

import json
from pathlib import Path

from core.model import Report

ROOT = Path(__file__).resolve().parent.parent


def load_expectations() -> dict:
    return json.loads((ROOT / "acceptance" / "expectations.json").read_text(encoding="utf-8"))


def _haystack(f) -> str:
    return " ".join((f.rule_id, f.where, f.quote, f.what)).lower()


def verify(example: str, reports: list[Report], exp: dict) -> dict:
    """-> {passed: bool, checks: [{ok, text}], score: (сошлось, всего)}"""
    findings = [f for r in reports for f in r.findings]
    artifacts: dict[str, str] = {}
    for r in reports:
        artifacts.update(r.artifacts)

    checks: list[dict] = []

    for want in exp.get("must_find", []):
        needle = want["contains"].lower()
        rule = want.get("rule_id", "").lower()
        hit = next((f for f in findings
                    if needle in _haystack(f) and (not rule or f.rule_id.lower() == rule)), None)
        checks.append({
            "ok": hit is not None,
            "text": f"нашёл: {want.get('rule_id', '')} {want['contains']}".strip(),
            "why": want.get("why", ""),
            "got": f"{hit.where} — {hit.what}" if hit else "",
        })

    for avoid in exp.get("must_not_find", []):
        needle = avoid["contains"].lower()
        bad = next((f for f in findings if needle in _haystack(f) and f.severity == "нарушение"), None)
        checks.append({
            "ok": bad is None,
            "text": f"не поднял ложную тревогу: {avoid['contains']}",
            "why": avoid.get("why", ""),
            "got": f"{bad.where} — {bad.what}" if bad else "",
        })

    for name in exp.get("must_produce", []):
        checks.append({"ok": name in artifacts, "text": f"выдал файл: {name}", "why": "", "got": ""})

    for want in exp.get("artifact_contains", []):
        text = artifacts.get(want["file"], "")
        if "times" in want:
            ok = text.count(want["text"]) == want["times"]
            label = f"{want['file']}: {want['text']} встречается {want['times']} раза"
            got = f"фактически {text.count(want['text'])}"
        else:
            ok = want["text"] in text
            label = f"{want['file']}: есть {want['text']}"
            got = ""
        checks.append({"ok": ok, "text": label, "why": want.get("why", ""), "got": got if not ok else ""})

    for avoid in exp.get("artifact_not_contains", []):
        text = artifacts.get(avoid["file"], "")
        checks.append({
            "ok": avoid["text"] not in text,
            "text": f"{avoid['file']}: не осталось «{avoid['text']}»",
            "why": avoid.get("why", ""), "got": "",
        })

    if exp.get("roundtrip"):
        ok = any("байт в байт" in c for r in reports for c in r.checked)
        checks.append({"ok": ok, "text": "обратный прогон вернул оригинал байт в байт", "why": "", "got": ""})

    passed = sum(1 for c in checks if c["ok"])
    return {
        "example": example,
        "title": exp.get("title", example),
        "checks": checks,
        "score": (passed, len(checks)),
        "passed": passed == len(checks) and len(checks) > 0,
    }
