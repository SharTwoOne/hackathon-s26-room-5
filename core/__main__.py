"""Точка входа.

  python3 -m core check examples/02-конфиг        - проверить один артефакт
  python3 -m core accept                          - прогнать всю приёмку
  python3 -m core check <папка> --json out.json   - отчёт машине
  python3 -m core accept --html ui/otchet.html    - страница с результатами
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import registry, render                     # noqa: E402
from core.acceptance import load_expectations, verify  # noqa: E402
from core.loader import load_inputs                    # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def run_one(folder: Path):
    inputs = load_inputs(folder)
    mods = registry.pick(inputs)
    return inputs, mods, [m.check(inputs) for m in mods]


def cmd_check(args) -> int:
    folder = Path(args.folder)
    inputs, mods, reports = run_one(folder)
    if not mods:
        print(f"ни один модуль не взялся за {folder}. Файлы: {', '.join(inputs) or '—'}")
        return 2
    print(f"модули: {', '.join(m.NAME for m in mods)}\n")
    print(render.to_text(folder.name, reports))
    if args.json:
        Path(args.json).write_text(render.to_json(folder.name, reports), encoding="utf-8")
        print(f"\nмашинный отчёт: {args.json}")
    if args.out:
        outdir = Path(args.out)
        outdir.mkdir(parents=True, exist_ok=True)
        for r in reports:
            for name, content in r.artifacts.items():
                (outdir / name).write_text(content, encoding="utf-8")
        print(f"файлы выложены в: {outdir}")
    return 0


def cmd_accept(args) -> int:
    exps = load_expectations()
    results = []
    for name, exp in exps.items():
        folder = ROOT / "examples" / name
        if not folder.is_dir():
            continue
        _, mods, reports = run_one(folder)
        res = verify(name, reports, exp)
        res["checkers"] = [m.NAME for m in mods]
        res["reports"] = reports
        results.append(res)

    print("ПРИЁМКА\n" + "=" * 72)
    for r in results:
        got, total = r["score"]
        mark = "ПРОШЛО" if r["passed"] else "НЕ ПРОШЛО"
        print(f"\n{r['example']} — {r['title']}")
        print(f"  модули: {', '.join(r['checkers']) or '—'}")
        print(f"  {mark}: {got} из {total}")
        for c in r["checks"]:
            if not c["ok"] or args.verbose:
                sign = "✓" if c["ok"] else "✗"
                extra = f"  ({c['got']})" if c["got"] else ""
                print(f"    {sign} {c['text']}{extra}")

    ok = sum(1 for r in results if r["passed"])
    checks_ok = sum(r["score"][0] for r in results)
    checks_all = sum(r["score"][1] for r in results)
    print("\n" + "=" * 72)
    print(f"ИТОГ: примеров пройдено {ok} из {len(results)} · проверок сошлось {checks_ok} из {checks_all}")

    if args.html:
        from core.report_page import build_page
        Path(args.html).write_text(build_page(results), encoding="utf-8")
        print(f"страница: {args.html}")
    return 0 if ok == len(results) else 1


def main() -> int:
    p = argparse.ArgumentParser(prog="core", description="Проверка артефакта до сдачи")
    sub = p.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("check", help="проверить один артефакт")
    c.add_argument("folder")
    c.add_argument("--json", help="куда положить машинный отчёт")
    c.add_argument("--out", help="куда выложить выданные файлы (обезличенный текст, mapping)")
    c.set_defaults(func=cmd_check)

    a = sub.add_parser("accept", help="прогнать приёмочные примеры")
    a.add_argument("--html", help="куда положить страницу с результатами")
    a.add_argument("-v", "--verbose", action="store_true")
    a.set_defaults(func=cmd_accept)

    args = p.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
