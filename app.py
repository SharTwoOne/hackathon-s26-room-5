#!/usr/bin/env python3
"""Приложение «Проверка перед сдачей».

Запуск:  python3 app.py
Дальше:  браузер откроется сам на http://localhost:8765

Ничего никуда не отправляет: работает целиком на этой машине.
"""
from __future__ import annotations

import json
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from core import registry                      # noqa: E402
from core.acceptance import load_expectations, verify   # noqa: E402
from core.export_md import to_markdown         # noqa: E402
from core.loader import load_inputs            # noqa: E402
from generator.compare import compare, compare_anonymizer   # noqa: E402
from generator.defects import KINDS, generate  # noqa: E402

PORT = 8765


def _anchor(finding: dict, inputs: dict[str, str]) -> tuple[str, int]:
    """Найти файл и строку, к которым относится находка.

    Сначала пробуем разобрать where вида «app.env:5». Если адрес не такой
    (в yaml и csv он смысловой: «вал-102 · диаметр_мм»), ищем цитату в тексте.
    """
    where = finding.get("where", "")
    head = where.split("·")[0].strip()
    if ":" in head:
        name, _, num = head.rpartition(":")
        if num.isdigit() and name in inputs:
            return name, int(num)
    if head in inputs:
        name = head
    else:
        name = next((n for n in inputs if n and n in where), "")
    if not name:
        # ищем по цитате во всех файлах
        quote = (finding.get("quote") or "").strip().splitlines()[0] if finding.get("quote") else ""
        for n, text in inputs.items():
            if quote and quote in text:
                return n, text.count("\n", 0, text.index(quote)) + 1
        return "", 0
    text = inputs.get(name, "")
    quote = (finding.get("quote") or "").strip()
    for probe in (quote, quote.split("·")[0].strip(), quote.split("=")[0].strip()):
        if probe and probe in text:
            return name, text.count("\n", 0, text.index(probe)) + 1
    return name, 0


def run_on(inputs: dict[str, str]) -> dict:
    """Прогнать все подходящие модули по набору файлов."""
    mods = registry.pick(inputs)
    reports = [m.check(inputs) for m in mods]
    findings, checked, notes, artifacts = [], [], [], {}
    for r in reports:
        findings += [f.as_dict() for f in r.findings]
        checked += r.checked
        notes += r.notes
        artifacts.update(r.artifacts)
    order = {"нарушение": 0, "вопрос": 1, "норма": 2}
    findings.sort(key=lambda f: (order.get(f["severity"], 9), f["rule_id"], f["where"]))
    for i, f in enumerate(findings):
        f["id"] = i
        f["file"], f["line"] = _anchor(f, inputs)
    return {
        "checkers": [{"name": m.NAME, "title": getattr(m, "TITLE", m.NAME)} for m in mods],
        "files": sorted(inputs),
        "sources": inputs,
        "findings": findings,
        "checked": checked,
        "notes": notes,
        "artifacts": artifacts,
        "counts": {
            "violations": sum(1 for f in findings if f["severity"] == "нарушение"),
            "questions": sum(1 for f in findings if f["severity"] == "вопрос"),
            "checked": len(checked),
        },
    }


def examples_list() -> list[dict]:
    exps = load_expectations()
    out = []
    for folder in sorted((ROOT / "examples").iterdir()):
        if not folder.is_dir():
            continue
        exp = exps.get(folder.name, {})
        expected = folder / "expected.md"
        out.append({
            "id": folder.name,
            "title": exp.get("title", folder.name),
            "files": sorted(p.name for p in (folder / "input").glob("*")) if (folder / "input").is_dir() else [],
            "expected": expected.read_text(encoding="utf-8") if expected.exists() else "",
        })
    return out


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):  # тише в консоли
        pass

    def _send(self, code: int, body: bytes, ctype: str):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _json(self, data, code=200):
        self._send(code, json.dumps(data, ensure_ascii=False).encode("utf-8"),
                   "application/json; charset=utf-8")

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            page = (ROOT / "ui" / "app.html").read_bytes()
            return self._send(200, page, "text/html; charset=utf-8")
        if self.path == "/report":
            page = (ROOT / "ui" / "index.html").read_bytes()
            return self._send(200, page, "text/html; charset=utf-8")
        if self.path == "/api/kinds":
            return self._json([{"id": k, "title": v[0], "about": v[1]} for k, v in KINDS.items()])
        if self.path == "/api/examples":
            return self._json(examples_list())
        if self.path == "/api/acceptance":
            exps = load_expectations()
            results = []
            for name, exp in exps.items():
                folder = ROOT / "examples" / name
                if not folder.is_dir():
                    continue
                inputs = load_inputs(folder)
                reports = [m.check(inputs) for m in registry.pick(inputs)]
                res = verify(name, reports, exp)
                results.append({"example": name, "title": res["title"],
                                "score": res["score"], "passed": res["passed"],
                                "checks": res["checks"]})
            return self._json({
                "results": results,
                "examples_passed": sum(1 for r in results if r["passed"]),
                "examples_total": len(results),
                "checks_passed": sum(r["score"][0] for r in results),
                "checks_total": sum(r["score"][1] for r in results),
            })
        return self._send(404, b"not found", "text/plain; charset=utf-8")

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        payload = json.loads(self.rfile.read(length) or b"{}")

        if self.path == "/api/run-example":
            folder = ROOT / "examples" / payload.get("id", "")
            if not folder.is_dir():
                return self._json({"error": "нет такого примера"}, 404)
            return self._json(run_on(load_inputs(folder)))

        if self.path == "/api/generate":
            kind = payload.get("kind", "config")
            n = int(payload.get("defects", 3))
            try:
                g = generate(kind, defects=n, seed=payload.get("seed"))
            except ValueError as e:
                return self._json({"error": str(e)}, 400)
            result = run_on(g["files"])
            if kind == "pii":
                cmp = compare_anonymizer(g, result["artifacts"])
            else:
                cmp = compare(g, result["findings"])
            return self._json({"generated": {k: v for k, v in g.items() if k != "files"},
                               "result": result, "compare": cmp})

        if self.path == "/api/export":
            md = to_markdown(payload.get("title", "проверка"),
                             payload.get("result") or {},
                             payload.get("compare"), payload.get("generated"),
                             payload.get("acceptance"))
            return self._send(200, md.encode("utf-8"), "text/markdown; charset=utf-8")

        if self.path == "/api/run":
            files = payload.get("files") or {}
            if not files:
                return self._json({"error": "файлы не пришли"}, 400)
            return self._json(run_on(files))

        return self._send(404, b"not found", "text/plain; charset=utf-8")


def main() -> int:
    srv = HTTPServer(("127.0.0.1", PORT), Handler)
    url = f"http://localhost:{PORT}/"
    print(f"Приложение запущено: {url}")
    print("Остановить — Ctrl+C. Наружу ничего не уходит.")
    threading.Timer(0.7, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nОстановлено.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
