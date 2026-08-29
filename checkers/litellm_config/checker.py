"""Конфиг litellm: тихие поломки, которые парсер пропускает.

Все шесть проверок ниже — из примеров, собранных заказчиком (06–11).
Их объединяет одно: YAML остаётся синтаксически валидным, сервис
поднимается, а работает не так. Такое глазами почти не ловится.

  П1  имя поля опечатано: custom_llm_provder вместо custom_llm_provider
  П2  кириллический двойник в имени: whisреr-сlоud выглядит как whisper-cloud
  П3  секрет открытым текстом вместо os.environ
  П4  значение не того типа: timeout строкой вместо числа
  П5  два блока с одинаковым model_name — маршрутизация недетерминированная
  П6  цена на порядки отличается от однотипной модели: похоже на опечатку
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from checkers._finding import Finding   # noqa: E402
from core.model import Report           # noqa: E402

NAME = "litellm_config"
TITLE = "Конфиг litellm: тихие поломки"

# Поля litellm_params, которые встречаются в рабочих конфигах.
KNOWN_PARAMS = {
    "model", "custom_llm_provider", "api_key", "api_base", "api_version",
    "timeout", "stream_timeout", "max_retries", "response_format", "organization",
    "rpm", "tpm", "max_tokens", "temperature", "top_p", "input_cost_per_token",
    "output_cost_per_token", "aws_region_name", "vertex_project", "vertex_location",
    "drop_params", "extra_headers", "seed", "num_retries", "mock_response",
}
KNOWN_INFO = {
    "mode", "input_cost_per_second", "output_cost_per_second", "input_cost_per_token",
    "output_cost_per_token", "max_tokens", "max_input_tokens", "max_output_tokens",
    "base_model", "supports_vision", "supports_function_calling", "id",
}
# Поля, которые обязаны быть числом.
NUMERIC_FIELDS = {"timeout", "stream_timeout", "max_retries", "num_retries", "rpm", "tpm",
                  "max_tokens", "temperature", "top_p", "seed",
                  "input_cost_per_second", "output_cost_per_second",
                  "input_cost_per_token", "output_cost_per_token"}

SECRET_VALUE = re.compile(r"^(sk-|pk-|api[_-]?key[-_]|gsk_|xai-|AIza)[A-Za-z0-9_\-]{6,}", re.I)
CYRILLIC = re.compile(r"[а-яёА-ЯЁ]")
LATIN = re.compile(r"[a-zA-Z]")


# Кириллические буквы, неотличимые от латинских на глаз.
HOMOGLYPH = {"а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "у": "y", "х": "x",
             "А": "A", "В": "B", "Е": "E", "К": "K", "М": "M", "Н": "H", "О": "O",
             "Р": "P", "С": "C", "Т": "T", "У": "Y", "Х": "X", "і": "i", "ѕ": "s"}


def _delatin(word: str) -> str:
    """Как имя выглядело бы, если бы двойников заменили на латиницу."""
    return "".join(HOMOGLYPH.get(c, c) for c in word)


def _same_field_number(lines: list[str], key: str, skip_line: int) -> str:
    """Как то же поле записано в соседнем блоке - там оно обычно правильное."""
    for i, raw in enumerate(lines, start=1):
        if i == skip_line:
            continue
        kv = _key_of(raw.lstrip("- ").rstrip())
        if kv and kv[0] == key:
            v = kv[1].strip().strip('"\'')
            if re.fullmatch(r"-?\d+(\.\d+)?", v):
                return v
    return ""


def _var_name(lines: list[str], at: int, key: str) -> str:
    """Имя переменной окружения для этого ключа.

    Сначала смотрим на адрес самого провайдера: у cloud.ru ключ называется
    CLOUD_API_KEY. Имя из соседнего блока брать нельзя - там ключ другого
    провайдера, и подсказка увела бы человека не туда.
    """
    host = ""
    for raw in lines[max(0, at - 6): at + 6]:
        m = re.search(r"api_base:\s*https?://([^\s/]+)", raw)
        if m:
            host = m.group(1)
            break
    if host:
        parts = [p for p in host.split(".") if p not in ("api", "www", "com", "ru", "org", "net", "v1")]
        if parts:
            return parts[-1].upper().replace("-", "") + "_API_KEY"
    for raw in lines:
        m = re.search(r"os\.environ/([A-Z0-9_]+)", raw)
        if m:
            return m.group(1)
    return key.upper()


def _orphan_ref(text: str, declared: dict) -> str:
    """Имя, на которое ссылается fallback, но которого нет среди объявленных."""
    for m in re.finditer(r"\[\"([\w.-]+)\"\]|\['([\w.-]+)'\]", text):
        name = m.group(1) or m.group(2)
        if name and name not in declared:
            return name
    return ""


def matches(inputs: dict[str, str]) -> bool:
    return any(n.lower().endswith((".yaml", ".yml")) and "model_list" in text
               for n, text in inputs.items())


def _distance(a: str, b: str) -> int:
    """Расстояние Левенштейна. Нужно, чтобы отличить опечатку от другого поля."""
    if a == b:
        return 0
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def _closest(word: str, known: set[str]) -> str | None:
    best, dist = None, 99
    for k in known:
        d = _distance(word, k)
        if d < dist:
            best, dist = k, d
    # опечатка — это одна-две правки в достаточно длинном слове
    return best if dist and dist <= 2 and len(word) > 5 else None


def _lines(text: str) -> list[str]:
    return text.split("\n")


def _key_of(line: str) -> tuple[str, str] | None:
    m = re.match(r"\s*([A-Za-z_][\w.]*)\s*:\s*(.*?)\s*$", line)
    return (m.group(1), m.group(2)) if m else None


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def check(inputs: dict[str, str]) -> Report:
    rep = Report()

    for fname, text in inputs.items():
        if not fname.lower().endswith((".yaml", ".yml")) or "model_list" not in text:
            continue
        lines = _lines(text)
        section = ""       # litellm_params | model_info | ""
        section_indent = 0
        model_names: dict[str, list[int]] = {}
        prices: list[tuple[str, float, int, str]] = []   # mode, цена, строка, модель
        current_model = ""
        current_mode = ""

        for i, raw in enumerate(lines, start=1):
            if not raw.strip() or raw.lstrip().startswith("#"):
                continue
            kv = _key_of(raw.lstrip("- ").rstrip())
            ind = _indent(raw)

            if kv and kv[0] in ("litellm_params", "model_info"):
                section, section_indent = kv[0], ind
                continue
            if section and ind <= section_indent and kv and kv[0] not in ("litellm_params", "model_info"):
                section = ""

            if not kv:
                continue
            key, value = kv

            if key == "model_name":
                current_model = value
                model_names.setdefault(value, []).append(i)
                # П2 — кириллический двойник
                if CYRILLIC.search(value) and LATIN.search(value):
                    latin = _delatin(value)
                    # то же имя латиницей часто уже есть в файле - в fallbacks
                    # или в router_settings. Тогда мы знаем, как было задумано.
                    was = latin if latin != value and latin in text else ""
                    quote = f"model_name: {value}" + (f"  (было: {was})" if was else "")
                    rep.findings.append(Finding(
                        rule_id="П2", rule_text="Идентификаторы записаны одним алфавитом",
                        where=f"{fname}:{i}", quote=quote,
                        what=f"в имени «{value}» кириллические буквы вперемешку с латиницей — "
                             f"глазами двойник не отличить"
                             + (f", а ссылки на «{was}» ниже по файлу не резолвятся" if was
                                else ", ссылки на это имя не сойдутся"),
                        hint="перенабрать имя латиницей"))
                else:
                    rep.notes.append(f"{fname}:{i}: имя модели «{value}» набрано одним алфавитом")

            if key == "mode":
                current_mode = value

            # П1 — опечатка в имени поля
            if section and key not in ("litellm_params", "model_info"):
                known = KNOWN_PARAMS if section == "litellm_params" else KNOWN_INFO
                if key not in known:
                    near = _closest(key, known)
                    if near:
                        rep.findings.append(Finding(
                            rule_id="П1", rule_text="Имена полей конфига написаны без опечаток",
                            where=f"{fname}:{i}", quote=raw.strip(),
                            what=f"поле «{key}» не распознаётся, похоже на «{near}» — "
                                 f"настройка молча не применится; YAML при этом валиден "
                                 f"и парсинг не падает",
                            hint=f"исправить на {near}"))
                    else:
                        rep.findings.append(Finding(
                            rule_id="П1", rule_text="Имена полей конфига написаны без опечаток",
                            where=f"{fname}:{i}", quote=raw.strip(),
                            what=f"поле «{key}» в {section} неизвестно",
                            severity="вопрос",
                            hint="проверить по документации провайдера"))

            # П3 — секрет открытым текстом
            if "key" in key.lower() or "token" in key.lower() or "secret" in key.lower():
                v = value.strip().strip('"\'')
                if v and not v.startswith(("os.environ", "env::", "${")):
                    if SECRET_VALUE.match(v) or (len(v) > 16 and " " not in v and "/" not in v):
                        var = _var_name(lines, i, key)
                        rep.findings.append(Finding(
                            rule_id="П3",
                            rule_text="Секреты в конфиге не хранятся — только ссылка на хранилище",
                            where=f"{fname}:{i}", quote=raw.strip(),
                            what=f"{key} записан открытым текстом вместо ссылки "
                                 f"os.environ/{var} — секрет попадает в конфиг-файл "
                                 f"и в репозиторий, а не тянется из хранилища",
                            hint=f"заменить значение на os.environ/{var}"))
                elif v.startswith(("os.environ", "env::", "${")):
                    rep.notes.append(f"{fname}:{i}: {key} тянется из хранилища, не из файла")

            # П4 — не тот тип значения
            if key in NUMERIC_FIELDS and value:
                v = value.strip()
                quoted = v.startswith(('"', "'"))
                bare = v.strip('"\'')
                if quoted or not re.fullmatch(r"-?\d+(\.\d+)?([eE][-+]?\d+)?", bare):
                    if bare and not bare.startswith(("os.environ", "${")):
                        # как то же поле записано в соседнем блоке - там оно верное
                        was = _same_field_number(lines, key, i) or re.sub(r"\D", "", bare) or "120"
                        rep.findings.append(Finding(
                            rule_id="П4",
                            rule_text="Числовые поля заданы числом, а не строкой",
                            where=f"{fname}:{i}",
                            quote=f"{key}: {v}  (было число: {was})",
                            what=f"{key} задан строкой вместо числа; YAML валиден "
                                 f"и парсинг не падает, но litellm ждёт число — "
                                 f"ошибка вылезет только в работе",
                            hint=f"убрать кавычки: {key}: {was}"))

            # цены копим для П6
            if key in ("input_cost_per_second", "output_cost_per_second"):
                try:
                    prices.append((current_mode or key, float(value), i, current_model))
                except ValueError:
                    pass

        # П5 — одно имя у разных блоков
        for name, places in model_names.items():
            if len(places) > 1:
                rep.findings.append(Finding(
                    rule_id="П5", rule_text="Имя модели уникально в пределах model_list",
                    where=f"{fname}:{places[0]}",
                    quote=f"оба блока: model_name: {name}"
                          + (f"  (второй был: {_orphan_ref(text, model_names)})"
                             if _orphan_ref(text, model_names) else ""),
                    what=f"имя «{name}» объявлено {len(places)} раза у разных провайдеров — "
                         f"неясно, кто отработает запрос, маршрутизация недетерминированная",
                    hint="дать блокам разные имена"))

        # П6 — цена выбивается на порядки среди однотипных моделей
        by_mode: dict[str, list[tuple[float, int, str]]] = {}
        for mode, price, line, model in prices:
            if price > 0:
                by_mode.setdefault(mode, []).append((price, line, model))
        for mode, rows in by_mode.items():
            if len(rows) < 2:
                continue
            low = min(r[0] for r in rows)
            for price, line, model in rows:
                if price / low >= 100:
                    rep.findings.append(Finding(
                        rule_id="П6", rule_text="Цены однотипных моделей одного порядка",
                        where=f"{fname}:{line}",
                        quote=f"input_cost_per_second: {price}  (было: {low})",
                        what=f"цена модели «{model}» в {price / low:,.0f} раз выше соседней "
                             f"({price} против {low}) — похоже на потерянный порядок величины, "
                             f"а не на реальный тариф; расходы посчитаются мимо",
                        severity="вопрос",
                        hint="сверить с прайсом провайдера"))
                else:
                    rep.notes.append(f"{fname}:{line}: цена {price} в пределах порядка соседних")

    if not rep.findings:
        rep.notes.append("тихих поломок в конфиге litellm не нашлось")
    return rep
