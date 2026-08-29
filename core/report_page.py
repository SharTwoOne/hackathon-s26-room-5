"""Страница приёмки. Собирается из фактического прогона, не рисуется руками."""
from __future__ import annotations

import html
from datetime import datetime

from core.artifact_block import artifact_block
from core.render import findings_html

MODULES = [
    ("text_checklist", "Документ против чеклиста",
     "Спецификация, регламент, раздаточные материалы против списка правил, написанного человеком.",
     "Пункты чеклиста опознаются по формулировке: запрещённые слова, нумерация разделов, "
     "аббревиатуры, дата и версия, заголовки таблиц, ссылки без версии, измеримость.",
     "Измеримое требование трогать нельзя. «Не более 2 секунд» - правило соблюдено."),
    ("config_env", "Конфиг против правил безопасности",
     "Файл окружения перед выкаткой: секреты, интерфейсы, отладка, порты.",
     "Пароль внутри строки подключения ловится, даже если значение похоже на ссылку. "
     "Пароль в отчёте маскируется - отчёт можно кинуть в чат.",
     "API_TOKEN_FILE - ссылка на файл вне репозитория, не секрет. Кричать на него нельзя."),
    ("tolerances", "Замеры против допусков",
     "Таблица измерений против таблицы номиналов. Плюс комплектность в обе стороны.",
     "Считается в Decimal: 11.96 минус 11.95 не должно превратиться в 0.00999999.",
     "Несимметричный допуск 12.00 +0.10/−0.05: значение 11.96 в допуске, это не брак."),
    ("anonymizer", "Обезличивание и обратный маппинг",
     "Текст наружу: люди, телефоны, почта, добавочные - в плейсхолдеры. Плюс mapping.json.",
     "Падежные формы склеиваются в одного человека: «Анна Соловьёва» и «Анной Соловьёвой» - "
     "PERSON-1. Каждое вхождение сохраняет свою форму, поэтому обратный прогон точный.",
     "Один человек - один плейсхолдер. INV-0042 и дата не персональные данные, их не трогаем."),
    ("agent_platform", "Конфиг платформы агентов",
     "litellm и tensorzero: ключи, секреты, цены моделей, связь функций и моделей.",
     "Правила собраны из интервью с заказчиком - своего чеклиста у него не было, "
     "критерии жили в опыте. Семь правил вынуты наружу и стали проверяемыми.",
     "Отрицательная цена за кэш - легальная скидка, а не ошибка."),
]

CSS = """
:root{
  --ground:#EEF1F4; --surface:#FFFFFF; --sunk:#E3E8ED;
  --ink:#0F171E; --ink-2:#42505E; --muted:#6E7C8A;
  --line:#D3DBE3; --line-2:#BCC7D2;
  --accent:#0B5FA8; --accent-soft:#E4EEF8;
  --bad:#A82018; --bad-soft:#FBE9E7;
  --warn:#8A5A00; --warn-soft:#FBF1DE;
  --good:#1F6146; --good-soft:#E4F1EA;
}
@media (prefers-color-scheme: dark){
  :root:not([data-theme="light"]){
    --ground:#0D1319; --surface:#141C24; --sunk:#101820;
    --ink:#E6ECF2; --ink-2:#AEBCC9; --muted:#7C8B99;
    --line:#243040; --line-2:#33445A;
    --accent:#6BA8E8; --accent-soft:#152634;
    --bad:#F08379; --bad-soft:#2A1614;
    --warn:#E0AC5C; --warn-soft:#291F10;
    --good:#67C79C; --good-soft:#12241C;
  }
}
:root[data-theme="dark"]{
  --ground:#0D1319; --surface:#141C24; --sunk:#101820;
  --ink:#E6ECF2; --ink-2:#AEBCC9; --muted:#7C8B99;
  --line:#243040; --line-2:#33445A;
  --accent:#6BA8E8; --accent-soft:#152634;
  --bad:#F08379; --bad-soft:#2A1614;
  --warn:#E0AC5C; --warn-soft:#291F10;
  --good:#67C79C; --good-soft:#12241C;
}
*{box-sizing:border-box}
body{
  margin:0; background:var(--ground); color:var(--ink);
  font-family:"Golos Text","Helvetica Neue",Arial,sans-serif;
  font-size:16px; line-height:1.55; -webkit-font-smoothing:antialiased;
}
.wrap{max-width:1080px; margin:0 auto; padding:0 24px 96px}
code,pre,.mono{font-family:"IBM Plex Mono",ui-monospace,Menlo,monospace}
.label{
  font-family:"IBM Plex Mono",monospace; font-size:11px; letter-spacing:.14em;
  text-transform:uppercase; color:var(--muted);
}
h1,h2,h3{text-wrap:balance; margin:0}
a{color:var(--accent)}

/* шапка: чертёжная разметка */
header{
  border-bottom:1px solid var(--line); background:var(--surface);
  background-image:linear-gradient(var(--line) 1px,transparent 1px),
                   linear-gradient(90deg,var(--line) 1px,transparent 1px);
  background-size:100% 40px,40px 100%;
  background-position:-1px -1px;
}
.hero{max-width:1080px; margin:0 auto; padding:56px 24px 44px; display:flex;
  gap:40px; align-items:flex-start; flex-wrap:wrap}
.hero-main{flex:1 1 460px; min-width:0}
h1{font-size:clamp(32px,4.4vw,50px); font-weight:600; letter-spacing:-.02em; line-height:1.06}
.tagline{margin:16px 0 0; font-size:18px; color:var(--ink-2); max-width:52ch}
.flow{display:flex; gap:10px; align-items:center; flex-wrap:wrap; margin-top:26px}
.flow span{
  font-family:"IBM Plex Mono",monospace; font-size:12.5px; padding:7px 12px;
  border:1px solid var(--line-2); background:var(--sunk); border-radius:2px;
}
.flow .arr{border:0; background:none; color:var(--muted); padding:0 2px}

/* приёмочный штамп */
.stamp{
  flex:0 0 auto; border:2px solid var(--accent); border-radius:3px;
  background:var(--surface); padding:20px 26px; min-width:230px;
}
.stamp .label{color:var(--accent)}
.stamp .big{
  font-family:"IBM Plex Mono",monospace; font-size:46px; font-weight:600;
  letter-spacing:-.03em; line-height:1; margin:8px 0 2px; font-variant-numeric:tabular-nums;
}
.stamp .sub{font-size:13px; color:var(--ink-2)}
.stamp .rule{height:1px; background:var(--line); margin:14px 0}

section{margin-top:56px}
.sec-head{display:flex; align-items:baseline; gap:14px; border-bottom:1px solid var(--line);
  padding-bottom:10px; margin-bottom:24px}
.sec-head h2{font-size:23px; font-weight:600; letter-spacing:-.01em}
.sec-head .label{margin-left:auto}
.lead{color:var(--ink-2); max-width:66ch; margin:0 0 22px}

/* модули */
.mods{display:grid; gap:16px; grid-template-columns:repeat(auto-fit,minmax(320px,1fr))}
.mod{background:var(--surface); border:1px solid var(--line); border-radius:3px; padding:20px}
.mod h3{font-size:17px; font-weight:600; margin-bottom:2px}
.mod .path{font-family:"IBM Plex Mono",monospace; font-size:11.5px; color:var(--muted)}
.mod p{margin:12px 0 0; font-size:14.5px; color:var(--ink-2)}
.mod .trap{
  margin-top:14px; padding:11px 13px; background:var(--warn-soft);
  border-left:2px solid var(--warn); font-size:13.5px; color:var(--ink);
}
.mod .trap b{font-family:"IBM Plex Mono",monospace; font-size:10.5px; letter-spacing:.12em;
  text-transform:uppercase; color:var(--warn); display:block; margin-bottom:4px; font-weight:500}

/* приёмка */
.ex{background:var(--surface); border:1px solid var(--line); border-radius:3px; margin-bottom:12px;
  overflow:hidden}
.ex summary{
  padding:15px 18px; cursor:pointer; display:flex; align-items:center; gap:14px;
  list-style:none; font-weight:500;
}
.ex summary::-webkit-details-marker{display:none}
.ex summary:hover{background:var(--sunk)}
.ex summary:focus-visible{outline:2px solid var(--accent); outline-offset:-2px}
.ex .name{flex:1; min-width:0}
.ex .name small{display:block; font-weight:400; color:var(--muted); font-size:13px}
.pill{
  font-family:"IBM Plex Mono",monospace; font-size:11.5px; padding:4px 9px; border-radius:2px;
  white-space:nowrap; font-variant-numeric:tabular-nums;
}
.pill.ok{background:var(--good-soft); color:var(--good); border:1px solid var(--good)}
.pill.no{background:var(--bad-soft); color:var(--bad); border:1px solid var(--bad)}
.checks{border-top:1px solid var(--line); padding:6px 18px 16px}
.chk{display:flex; gap:11px; padding:8px 0; font-size:14px; border-bottom:1px solid var(--line)}
.chk:last-child{border-bottom:0}
.chk .m{font-family:"IBM Plex Mono",monospace; font-weight:600; flex:0 0 14px}
.chk.y .m{color:var(--good)} .chk.n .m{color:var(--bad)}
.chk .why{color:var(--muted); font-size:13px}

/* находки */
.f{background:var(--surface); border:1px solid var(--line); border-left-width:3px;
  border-radius:3px; padding:14px 16px; margin-bottom:10px}
.f.viol{border-left-color:var(--bad)} .f.ques{border-left-color:var(--warn)}
.fh{display:flex; gap:12px; align-items:baseline; flex-wrap:wrap}
.rid{font-family:"IBM Plex Mono",monospace; font-size:11px; letter-spacing:.1em;
  text-transform:uppercase; padding:3px 7px; border-radius:2px}
.viol .rid{background:var(--bad-soft); color:var(--bad)}
.ques .rid{background:var(--warn-soft); color:var(--warn)}
.where{font-family:"IBM Plex Mono",monospace; font-size:12.5px; color:var(--ink-2);
  word-break:break-all}
.what{margin-top:9px; font-weight:500}
.quote{
  margin:10px 0 0; padding:10px 12px; background:var(--sunk); border-radius:2px;
  font-size:12.5px; overflow-x:auto; white-space:pre-wrap; word-break:break-word; color:var(--ink-2);
}
.rule,.hint{font-size:13px; color:var(--muted); margin-top:8px}
.hint{color:var(--accent)}
.empty{color:var(--muted); font-style:italic}

pre.cmd{
  background:var(--surface); border:1px solid var(--line); border-radius:3px;
  padding:16px 18px; overflow-x:auto; font-size:13px; line-height:1.9; margin:0;
}
pre.cmd .c{color:var(--muted)}
.two{display:grid; gap:16px; grid-template-columns:repeat(auto-fit,minmax(300px,1fr))}
.note{background:var(--accent-soft); border-left:2px solid var(--accent); padding:14px 16px;
  font-size:14px; border-radius:0 3px 3px 0}
footer{margin-top:64px; padding-top:20px; border-top:1px solid var(--line);
  color:var(--muted); font-size:13px; display:flex; gap:16px; flex-wrap:wrap}
.art-block{background:var(--surface); border:1px solid var(--line); border-radius:3px;
  margin-bottom:18px; overflow:hidden}
.art-head{padding:16px 18px; border-bottom:1px solid var(--line)}
.art-head h3{font-size:18px; font-weight:600}
.art-head .files{font-family:"IBM Plex Mono",monospace; font-size:11.5px; color:var(--muted);
  margin-top:4px}
.stats{display:flex; gap:9px; flex-wrap:wrap; padding:14px 18px 4px}
.stat{border:1px solid var(--line); border-radius:3px; padding:8px 12px; min-width:88px}
.stat .n{font-family:"IBM Plex Mono",monospace; font-size:19px; line-height:1.2;
  font-variant-numeric:tabular-nums}
.stat.bad{border-color:var(--bad); background:var(--bad-soft)} .stat.bad .n{color:var(--bad)}
.stat.warn{border-color:var(--warn); background:var(--warn-soft)} .stat.warn .n{color:var(--warn)}
.stat.good{border-color:var(--good); background:var(--good-soft)} .stat.good .n{color:var(--good)}
.art-body{padding:12px 18px 18px}
.art-body .f{margin-bottom:9px}
details.fold{border-top:1px solid var(--line); margin-top:4px}
details.fold>summary{padding:12px 18px; cursor:pointer; list-style:none; font-size:14px;
  color:var(--ink-2); display:flex; gap:9px; align-items:center}
details.fold>summary::-webkit-details-marker{display:none}
details.fold>summary::before{content:"▸"; color:var(--muted); font-size:11px}
details.fold[open]>summary::before{content:"▾"}
details.fold>summary:hover{background:var(--sunk)}
.fold-body{padding:2px 18px 16px}
.ok-list{margin:0; padding:0; list-style:none}
.ok-list li{padding:6px 0; border-bottom:1px solid var(--line); font-size:13.5px;
  color:var(--ink-2); display:flex; gap:9px}
.ok-list li:last-child{border-bottom:0}
.ok-list .m{color:var(--good); font-family:"IBM Plex Mono",monospace}
pre.art{margin:8px 0 0; padding:12px 14px; background:var(--sunk); border-radius:2px;
  font-size:12.5px; overflow-x:auto; white-space:pre-wrap; word-break:break-word}
.art-name{font-family:"IBM Plex Mono",monospace; font-size:12px; color:var(--ink-2);
  margin-top:12px}
.clean{padding:14px 18px; color:var(--good); font-size:14px}
@media (prefers-reduced-motion:reduce){*{animation:none!important; transition:none!important}}
"""


def _esc(s) -> str:
    return html.escape(str(s or ""))


def build_page(results: list[dict]) -> str:
    ex_ok = sum(1 for r in results if r["passed"])
    chk_ok = sum(r["score"][0] for r in results)
    chk_all = sum(r["score"][1] for r in results)

    # блок приёмки
    ex_html = []
    for r in results:
        got, total = r["score"]
        cls = "ok" if r["passed"] else "no"
        checks = "\n".join(
            f'<div class="chk {"y" if c["ok"] else "n"}"><span class="m">{"✓" if c["ok"] else "✗"}</span>'
            f'<span>{_esc(c["text"])}'
            + (f'<span class="why"> — {_esc(c["why"])}</span>' if c.get("why") else "")
            + (f'<span class="why"> [{_esc(c["got"])}]</span>' if c.get("got") else "")
            + "</span></div>"
            for c in r["checks"])
        ex_html.append(
            f'<details class="ex"><summary><span class="pill {cls}">{got}/{total}</span>'
            f'<span class="name">{_esc(r["title"])}<small>examples/{_esc(r["example"])} · '
            f'модуль {_esc(", ".join(r["checkers"]))}</small></span></summary>'
            f'<div class="checks">{checks}</div></details>')

    blocks = "\n".join(artifact_block(r) for r in results)
    total_viol = sum(len(rep.violations) for r in results for rep in r["reports"])
    total_ques = sum(len(rep.questions) for r in results for rep in r["reports"])

    mods_html = "\n".join(
        f'<article class="mod"><h3>{_esc(t)}</h3><div class="path">checkers/{_esc(n)}/</div>'
        f'<p>{_esc(what)}</p><p>{_esc(how)}</p>'
        f'<div class="trap"><b>чего делать нельзя</b>{_esc(trap)}</div></article>'
        for n, t, what, how, trap in MODULES)

    now = datetime.now().strftime("%d.%m.%Y, %H:%M")

    return f"""<meta charset="utf-8">
<title>Проверка перед сдачей</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Golos+Text:wght@400;500;600&family=IBM+Plex+Mono:wght@400;500;600&display=swap">
<style>{CSS}</style>

<header>
  <div class="hero">
    <div class="hero-main">
      <div class="label">Хакатон AI Mindset S26 · «Чужая боль» · комната 5</div>
      <h1>Проверка артефакта до сдачи</h1>
      <p class="tagline">Артефакт и чеклист на входе, отчёт о расхождениях на выходе:
        что нарушено, где именно, по какому пункту. Решение «пропускать или нет»
        остаётся за человеком - инструмент делает видимым.</p>
      <div class="flow">
        <span>артефакт</span><span class="arr">+</span><span>чеклист правил</span>
        <span class="arr">→</span><span>модуль проверки</span>
        <span class="arr">→</span><span>отчёт с точным местом</span>
      </div>
    </div>
    <div class="stamp">
      <div class="label">Приёмка</div>
      <div class="big">{ex_ok}<span style="color:var(--muted)">/{len(results)}</span></div>
      <div class="sub">примеров прошло</div>
      <div class="rule"></div>
      <div class="big" style="font-size:30px">{chk_ok}<span style="color:var(--muted)">/{chk_all}</span></div>
      <div class="sub">проверок сошлось</div>
    </div>
  </div>
</header>

<div class="wrap">

<section>
  <div class="sec-head"><h2>Как это работает</h2><span class="label">три шага</span></div>
  <p class="lead">На вход подаётся папка с артефактом. Ядро смотрит, что за файлы внутри,
    и само выбирает подходящие модули - списка модулей в общем файле нет, ядро обходит
    папку <code>checkers/</code>. Каждый модуль возвращает находки в одном формате.</p>
  <div class="two">
    <div>
      <div class="label">Одна находка - пять полей</div>
      <pre class="cmd">rule_id    <span class="c">п.3 / правило 1 - как в чеклисте</span>
rule_text  <span class="c">текст правила дословно</span>
where      <span class="c">app.env:5 · вал-102 · диаметр_мм</span>
quote      <span class="c">то самое место в артефакте</span>
what       <span class="c">что не так, одной фразой</span>
hint       <span class="c">что сделать</span></pre>
    </div>
    <div>
      <div class="label">Три степени</div>
      <div class="f viol"><div class="fh"><span class="rid">нарушение</span></div>
        <div class="what">факт установлен машиной</div></div>
      <div class="f ques"><div class="fh"><span class="rid">вопрос</span></div>
        <div class="what">похоже на нарушение, но решает человек</div></div>
      <div class="note">Что машина проверить не смогла, попадает в раздел
        «не проверено» - иначе отчёт врёт молчанием.</div>
    </div>
  </div>
</section>

<section>
  <div class="sec-head"><h2>Пять модулей</h2><span class="label">один участник - одна папка</span></div>
  <p class="lead">Половина работы - поймать нарушение. Вторая половина, и она важнее -
    не поднять тревогу там, где всё в порядке. Проверяльщик, который кричит на каждый
    второй нормальный файл, человек выключит на третий день. Поэтому у каждого модуля
    отдельно проверяется, чего он делать не должен.</p>
  <div class="mods">{mods_html}</div>
</section>

<section>
  <div class="sec-head"><h2>Приёмка</h2><span class="label">нажмите строку, чтобы раскрыть</span></div>
  <p class="lead">Каждый пример из <code>examples/</code> прогоняется и сверяется с ожиданиями:
    что обязано найтись и на что нельзя срабатывать. Формулировка «прошло N из M» считается
    машиной, а не глазами.</p>
  {"".join(ex_html)}
</section>

<section>
  <div class="sec-head"><h2>Отчёты по артефактам</h2><span class="label">разделы раскрываются</span></div>
  <p class="lead">Пять артефактов, каждый со своим типом правил. Ниже полный отчёт по каждому:
    что нарушено, что вынесено человеку на решение, что проверено и признано нормой.
    Пятый - не синтетика, а настоящий конфиг, который заказчик выложил во время интервью.</p>
  {blocks}
</section>

<section>
  <div class="sec-head"><h2>Как запустить</h2><span class="label">без зависимостей, кроме pyyaml</span></div>
  <pre class="cmd"><span class="c"># проверить один артефакт</span>
python3 -m core check examples/02-конфиг

<span class="c"># прогнать всю приёмку и пересобрать эту страницу</span>
python3 -m core accept --html ui/index.html

<span class="c"># обезличить текст и забрать mapping.json</span>
python3 -m core check examples/04-обезличивание --out out/</pre>
</section>

<footer>
  <span>Собрано прогоном {_esc(now)}</span>
  <span>Страница пересобирается командой accept - цифры в ней всегда фактические</span>
</footer>
</div>
"""
