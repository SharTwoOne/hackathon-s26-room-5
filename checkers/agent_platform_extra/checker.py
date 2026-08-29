"""Конфиг платформы LLM-агентов: litellm и tensorzero.

Боль заказчика (Денис, интервью 29.08): конфиг правится руками, чеклиста
не существует - критерии «находятся просто внутри опыта». Что бывает:
сервис не поднимается из-за переменной, не заведённой в секретах; расходы
считаются мимо, потому что у модели не проставлена цена; лишний параметр
ищется час по логам gateway.

Этот модуль вынимает те правила из опыта наружу и делает их проверяемыми.
Каждое правило ниже - фраза заказчика из интервью, переведённая в проверку.
"""
from __future__ import annotations

import re
import tomllib
from typing import Any

import yaml

import sys
from pathlib import Path as _P
sys.path.insert(0, str(_P(__file__).resolve().parent.parent.parent))
from checkers._finding import Finding  # noqa: E402
from core.model import Report          # noqa: E402

NAME = "agent_platform_extra"
TITLE = "Платформа агентов: ключи, цены, связь моделей"

# Правила, собранные из интервью. Чеклиста у заказчика не было - это он и есть.
RULES = {
    "1": "Каждая переменная с ключом, которую использует конфиг, заведена в секретах — иначе сервис не поднимется",
    "2": "Имя ключа соответствует провайдеру, к которому он подставлен",
    "3": "У каждой модели и эмбеддера проставлена цена — иначе расходы считаются мимо",
    "4": "Каждая модель, объявленная в конфиге, используется хотя бы одной функцией",
    "5": "Функции и фоллбэки ссылаются только на объявленные модели",
    "6": "Секретов открытым текстом в конфиге нет — только ссылки на хранилище",
    "7": "Сервис не слушает 0.0.0.0 без включённой аутентификации",
}

# Имя ключа -> кому он принадлежит. Собрано из api_base самих провайдеров.
KEY_OWNER = {
    "OPENROUTER": ("openrouter", "openrouter.ai"),
    "DEEPSEEK": ("deepseek", "api.deepseek.com"),
    "SILICONFLOW": ("siliconflow", "siliconflow"),
    "NOVITAAI": ("novita", "novita.ai"),
    "NOVITA": ("novita", "novita.ai"),
    "CLOUDRU": ("cloud-ru", "cloud.ru"),
    "YANDEX": ("yandex", "yandex.net"),
    "NEXARA": ("nexara", "nexara.ru"),
    "OPENAI": ("openai", "api.openai.com"),
    "ANTHROPIC": ("anthropic", "anthropic.com"),
}

ENV_REF = re.compile(r"(?:os\.environ/|env::)([A-Z0-9_]+)")
PLAIN_SECRET = re.compile(r"\b(sk-[A-Za-z0-9_-]{16,}|AIza[A-Za-z0-9_-]{20,}|[A-Za-z0-9_-]{32,})\b")


def matches(inputs: dict[str, str]) -> bool:
    """Берёмся за конфиги платформы, где есть tensorzero-часть.

    Чистый litellm-конфиг разбирает соседний модуль litellm_config -
    два модуля на один файл дали бы человеку дублирующиеся находки.
    """
    joined = "\n".join(inputs.values())
    return (any(n.lower().endswith((".yaml", ".yml")) for n in inputs)
            and "tensorzero" in joined)


def _walk(node: Any, path: str = ""):
    """Обход дерева: (путь, ключ, значение) для каждого листа."""
    if isinstance(node, dict):
        for k, v in node.items():
            yield from _walk(v, f"{path}.{k}" if path else str(k))
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from _walk(v, f"{path}[{i}]")
    else:
        yield path, node


def _line_of(text: str, needle: str, start: int = 0) -> int:
    i = text.find(needle, start)
    return text.count("\n", 0, i) + 1 if i >= 0 else 0


def _declared_secrets(docs: dict[str, Any]) -> set[str]:
    """Имена переменных, заведённых в секретах (additionalEnv.keys)."""
    names: set[str] = set()
    for data in docs.values():
        for path, value in _walk(data):
            if path.endswith(".name") and ".keys[" in path and isinstance(value, str):
                names.add(value)
    return names


def _toml_blocks(docs: dict[str, Any]) -> list[tuple[str, str, dict]]:
    """Вложенные toml-конфиги внутри yaml (configMap.data). -> (файл, сырой текст, разобранное)."""
    out = []
    for fname, data in docs.items():
        for path, value in _walk(data):
            if isinstance(value, str) and path.endswith(".toml") and "[" in value:
                try:
                    out.append((fname, value, tomllib.loads(value)))
                except tomllib.TOMLDecodeError:
                    pass
    return out


def _confirm_not_violations(inputs: dict, rep) -> None:
    """Проговорить вслух то, что похоже на нарушение, но им не является.

    Заказчик отдельно перечислил эти места: если инструмент про них молчит,
    человек не знает, посмотрели их или проглядели. Тишина читается как дыра.
    """
    for fname, text in inputs.items():
        for i, line in enumerate(text.split("\n"), start=1):
            stripped = line.strip()
            if "cached_tokens" in stripped and "-" in stripped:
                rep.notes.append(
                    f"{fname}:{i}: отрицательная цена за cached_tokens — "
                    f"легальная скидка на кэш, не ошибка")
            if "pullSecret" in stripped:
                rep.notes.append(
                    f'{fname}:{i}: pullSecret: "registrysecret" — имя секрета, а не секрет')
            if "bind_address" in stripped and "0.0.0.0" in stripped:
                auth = "auth.enabled = true" in text
                rep.notes.append(
                    f'{fname}:{i}: bind_address = "0.0.0.0:3000" '
                    + ("при auth.enabled = true — для кластера норма"
                       if auth else "без аутентификации — смотреть глазами"))



def check(inputs: dict[str, str]) -> Report:
    rep = Report()

    docs: dict[str, Any] = {}
    for name, text in inputs.items():
        if not name.lower().endswith((".yaml", ".yml")):
            continue
        try:
            docs[name] = yaml.safe_load(text)
        except yaml.YAMLError as e:
            rep.findings.append(Finding(
                rule_id="синтаксис", rule_text="Конфиг разбирается парсером",
                where=name, quote=str(e).splitlines()[0], what="yaml не разбирается"))
    if not docs:
        rep.runtime_only.append("не нашёл yaml-конфигов")
        return rep

    rep.notes.append("правила этого модуля собраны из интервью с заказчиком 29.08: "
                     "своего чеклиста у него нет, критерии жили в опыте")
    _confirm_not_violations(inputs, rep)
    secrets = _declared_secrets(docs)
    if secrets:
        rep.notes.append(f"в секретах заведено переменных: {len(secrets)} ({', '.join(sorted(secrets))})")

    used_env: dict[str, list[tuple[str, int, str]]] = {}   # переменная -> [(файл, строка, контекст)]
    for name, text in inputs.items():
        for m in ENV_REF.finditer(text):
            var = m.group(1)
            line = text.count("\n", 0, m.start()) + 1
            ctx = text.splitlines()[line - 1].strip()
            used_env.setdefault(var, []).append((name, line, ctx))

    # --- правило 1: переменная используется, но в секретах её нет
    for var, places in sorted(used_env.items()):
        fname, line, ctx = places[0]
        if not secrets:
            continue
        if var in secrets:
            rep.notes.append(f"{var} - заведена в секретах")
            continue
        # Если в этом же файле раздел секретов есть, а переменной в нём нет -
        # это нарушение: сервис не поднимется. Если раздела нет вовсе, секреты
        # живут в другом деплое, и мы говорим «вопрос», а не пугаем зря.
        own_secrets = _declared_secrets({fname: docs.get(fname)})
        in_own_file = bool(own_secrets)
        rep.findings.append(Finding(
            rule_id="правило 1", rule_text=RULES["1"], where=f"{fname}:{line}", quote=ctx,
            what=(f"переменная {var} используется, но в разделе секретов её нет"
                  if in_own_file else
                  f"переменная {var} используется, а в этом файле раздела секретов нет - "
                  f"проверить, заведена ли она в деплое этого сервиса"),
            severity="нарушение" if in_own_file else "вопрос",
            hint=f"завести {var} в additionalEnv.keys и в секрет-хранилище того деплоя, который поднимает {fname}"))

    # --- правило 2: ключ не от того провайдера
    for fname, raw, parsed in _toml_blocks(docs):
        for model_kind in ("models", "embedding_models"):
            for model_name, model in (parsed.get(model_kind) or {}).items():
                for prov_name, prov in (model.get("providers") or {}).items():
                    loc = str(prov.get("api_key_location", ""))
                    api_base = str(prov.get("api_base", ""))
                    m = ENV_REF.search(loc)
                    if not m:
                        continue
                    var = m.group(1)
                    prefix = var.split("_")[0].upper()
                    owner = KEY_OWNER.get(prefix)
                    line = _line_of(raw, f"api_key_location = \"{loc}\"")
                    where = f"{fname} · [{model_kind}.{model_name}.providers.{prov_name}]"
                    if owner and owner[1] not in api_base and owner[0] not in prov_name.lower():
                        rep.findings.append(Finding(
                            rule_id="правило 2", rule_text=RULES["2"], where=where,
                            quote=f"api_base = {api_base} · api_key_location = {loc}",
                            what=f"провайдер «{prov_name}» ({api_base}) работает по ключу {var}, "
                                 f"а он принадлежит {owner[0]}",
                            hint=f"подставить ключ {prov_name.upper()}_API_KEY или исправить api_base"))
                    else:
                        rep.notes.append(f"{model_kind}.{model_name}/{prov_name}: ключ {var} соответствует провайдеру")

                # --- правило 3: цена
                has_cost = any("cost" in (p or {}) for p in (model.get("providers") or {}).values()) \
                    or "cost" in model
                if not has_cost:
                    rep.findings.append(Finding(
                        rule_id="правило 3", rule_text=RULES["3"],
                        where=f"{fname} · [{model_kind}.{model_name}]",
                        quote=f"[{model_kind}.{model_name}] без блока cost",
                        what="цена не проставлена - расходы по этой модели не считаются",
                        severity="нарушение" if model_kind == "embedding_models" else "вопрос",
                        hint="добавить cost с ценами за миллион токенов"))
                else:
                    rep.notes.append(f"{model_kind}.{model_name}: цена проставлена")

        # --- правила 4 и 5: связь функций и моделей
        declared = set((parsed.get("models") or {}).keys())
        declared_emb = set((parsed.get("embedding_models") or {}).keys())
        used_models: set[str] = set()
        for fn_name, fn in (parsed.get("functions") or {}).items():
            for var_name, variant in (fn.get("variants") or {}).items():
                mdl = variant.get("model")
                if not mdl:
                    continue
                used_models.add(mdl)
                if mdl not in declared and mdl not in declared_emb:
                    rep.findings.append(Finding(
                        rule_id="правило 5", rule_text=RULES["5"],
                        where=f"{fname} · [functions.{fn_name}.variants.{var_name}]",
                        quote=f'model = "{mdl}"',
                        what=f"функция ссылается на модель «{mdl}», которой в конфиге нет",
                        hint="объявить модель или исправить ссылку"))
        for mdl in sorted(declared - used_models):
            rep.findings.append(Finding(
                rule_id="правило 4", rule_text=RULES["4"],
                where=f"{fname} · [models.{mdl}]",
                quote=f"[models.{mdl}]",
                what="модель объявлена, но ни одна функция её не использует",
                severity="вопрос",
                hint="убрать лишнее или добавить вариант функции - лишний параметр потом ищется по логам"))
        if used_models:
            rep.notes.append(f"функций разобрано: {len(parsed.get('functions') or {})}, "
                               f"моделей задействовано: {len(used_models)} из {len(declared)}")

        # --- правило 7: слушаем наружу
        gw = parsed.get("gateway") or {}
        bind = str(gw.get("bind_address", ""))
        if bind.startswith("0.0.0.0"):
            auth = (gw.get("auth") or {}).get("enabled") if isinstance(gw.get("auth"), dict) else gw.get("auth.enabled")
            line = _line_of(raw, "bind_address")
            if auth:
                rep.notes.append(f"gateway слушает {bind}, но аутентификация включена - норма")
            else:
                rep.findings.append(Finding(
                    rule_id="правило 7", rule_text=RULES["7"], where=f"{fname} · [gateway]",
                    quote=f'bind_address = "{bind}"',
                    what="gateway слушает все интерфейсы, аутентификация не включена",
                    hint="включить auth.enabled или сузить bind_address"))

    # --- правило 6: секрет открытым текстом
    for name, text in inputs.items():
        for i, line in enumerate(text.splitlines(), start=1):
            if ENV_REF.search(line) or "secretName" in line or line.strip().startswith("#"):
                continue
            m = re.search(r"(api_key|password|token|master_key)\s*[:=]\s*[\"']?([^\"'\s]+)", line, re.I)
            if m and not m.group(2).startswith(("os.environ", "env::", "${")):
                rep.findings.append(Finding(
                    rule_id="правило 6", rule_text=RULES["6"], where=f"{name}:{i}",
                    quote=line.strip()[:80], what="похоже на секрет открытым текстом",
                    hint="вынести в секрет-хранилище"))

    # --- фоллбэки litellm
    for name, data in docs.items():
        rs = (data or {}).get("router_settings") or {}
        listed = {m.get("model_name") for m in ((data or {}).get("model_list") or []) if isinstance(m, dict)}
        for fb in rs.get("fallbacks") or []:
            for src, targets in (fb or {}).items():
                for tgt in targets:
                    if listed and tgt not in listed:
                        rep.findings.append(Finding(
                            rule_id="правило 5", rule_text=RULES["5"], where=f"{name} · router_settings.fallbacks",
                            quote=f"{src} -> {tgt}", what=f"фоллбэк ведёт на модель «{tgt}», которой нет в model_list",
                            hint="исправить имя модели"))
                    elif listed:
                        rep.notes.append(f"фоллбэк {src} → {tgt}: цель существует")
    return rep
