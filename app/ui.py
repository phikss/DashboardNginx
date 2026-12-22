"""Rendu HTML côté serveur : aucun JavaScript.

Toutes les valeurs issues des logs passent par esc() avant insertion.
Thème « Ocean Depths » (theme-factory), en mode nuit (défaut) ou jour.
Le mode est porté par le paramètre d'URL ?theme=jour, comme les filtres.
"""
import html
import math
from urllib.parse import quote, urlencode

from worldmap import WORLD_PATH

BANS_SHOWN = 300

CSS = """
/* Tokens : mode nuit (défaut) */
:root {
  --bg: #1a2332;          /* navy profond, fond */
  --text: #f1faee;        /* crème, texte principal */
  --muted: #a8dadc;       /* seafoam, texte secondaire */
  --dim: rgba(168, 218, 220, .62);
  --line: rgba(168, 218, 220, .14);
  --field: #213049;       /* champs de saisie, teinte dérivée du navy */
  --accent: #2d8b8b;      /* teal : pic et point « banni » uniquement */
  --bar: rgba(168, 218, 220, .26);
  --mono: ui-monospace, "SFMono-Regular", Menlo, Consolas, monospace;
  --sans: "DejaVu Sans", system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
  --row: 40px;
}
/* Mode jour : même palette, inversée (crème en fond, navy en texte) */
html.jour {
  --bg: #f1faee;
  --text: #1a2332;
  --muted: #2f5d66;
  --dim: rgba(26, 35, 50, .62);
  --line: rgba(26, 35, 50, .14);
  --field: #ffffff;
  --bar: rgba(26, 35, 50, .22);
}
* { box-sizing: border-box; }
html { background: var(--bg); }
body { margin: 0; color: var(--text); font: 15px/1.55 var(--sans); -webkit-font-smoothing: antialiased; }
main { max-width: 960px; margin: 0 auto; padding: 48px 24px 96px; }
a { color: var(--text); }
:focus-visible { outline: 2px solid var(--muted); outline-offset: 3px; border-radius: 2px; }

/* En-tête */
.head { display: flex; justify-content: space-between; align-items: center; gap: 16px 32px; flex-wrap: wrap; }
.nav { display: flex; align-items: center; gap: 24px; flex-wrap: wrap; }
.nav h1 { margin: 0; font-size: 16px; font-weight: 600; }
.nav a { color: var(--dim); text-decoration: none; font-size: 14px; padding: 4px 0; border-bottom: 2px solid transparent; }
.nav a:hover { color: var(--text); }
.nav a.on { color: var(--text); border-bottom-color: var(--accent); }
.side { display: flex; align-items: center; gap: 16px; flex-wrap: wrap; }
.stamp { color: var(--dim); font: 12px var(--mono); }
.stamp.err { color: var(--muted); }
.stamp.err::before { content: "● "; color: var(--accent); }
.theme { color: var(--dim); font-size: 13px; text-decoration: none; padding: 4px 12px;
         border: 1px solid var(--line); border-radius: 999px; white-space: nowrap; }
.theme:hover { color: var(--text); border-color: var(--muted); }
.theme { display: inline-flex; align-items: center; gap: 6px; }
.theme svg { width: 14px; height: 14px; flex: none; fill: none; stroke: currentColor; stroke-width: 2;
             stroke-linecap: round; stroke-linejoin: round; }

/* Filtres généraux */
form.top { display: flex; flex-wrap: wrap; align-items: flex-end; gap: 16px; margin: 40px 0 0; }
label { display: flex; flex-direction: column; gap: 6px; color: var(--dim); font-size: 12px; }
input, select, button { font: 14px var(--sans); color: var(--text); background: var(--field);
                        border: 1px solid var(--line); border-radius: 6px; padding: 8px 10px; min-height: 36px; }
input::placeholder { color: var(--dim); }
input.mono { font-family: var(--mono); font-size: 13px; }
select { min-width: 150px; }
input[name="ip"] { min-width: 180px; }
button { cursor: pointer; padding: 8px 16px; }
button:hover { border-color: var(--muted); }

/* Synthèse : la phrase est le point d'entrée */
.summary { margin: 48px 0 0; font-size: 26px; line-height: 1.4; font-weight: 400; color: var(--muted); }
.summary b { color: var(--text); font-weight: 600; font-variant-numeric: tabular-nums; }
.summary .ban { color: var(--text); font-weight: 600; }
.summary .ban::before { content: "● "; color: var(--accent); }

/* Sections */
section { margin-top: 56px; }
.sec-head { display: flex; justify-content: space-between; align-items: center; gap: 16px; flex-wrap: wrap;
            margin-bottom: 16px; padding-bottom: 12px; border-bottom: 1px solid var(--line); }
h2 { margin: 0; font-size: 15px; font-weight: 600; }
.dim { color: var(--dim); font-weight: 400; }
.sub { color: var(--dim); font-size: 13px; margin: 0 0 16px; }
.pf { display: flex; align-items: center; gap: 8px; }
.pf input { min-width: 200px; }
.clear { color: var(--dim); font-size: 13px; text-decoration: underline; text-underline-offset: 3px; }

/* Période du graphe */
.seg { display: inline-flex; gap: 4px; }
.seg a { color: var(--dim); text-decoration: none; font-size: 13px; padding: 4px 10px; border-radius: 6px; }
.seg a:hover { color: var(--text); }
.seg a.on { color: var(--text); background: var(--field); }

/* Graphe */
.chart { display: grid; align-items: end; gap: 3px; height: 128px; border-bottom: 1px solid var(--line); }
.bar { position: relative; background: var(--bar); min-height: 2px; border-radius: 2px 2px 0 0; }
.bar.hot { background: var(--accent); }
.bar:hover { background: var(--muted); }
.bar:hover::after {
  content: attr(data-tip); position: absolute; bottom: 100%; left: 50%; transform: translateX(-50%);
  margin-bottom: 8px; background: var(--text); color: var(--bg); font: 12px var(--mono);
  padding: 4px 8px; border-radius: 4px; white-space: nowrap; z-index: 5; pointer-events: none;
}
.axis { display: grid; gap: 3px; margin-top: 8px; height: 16px; }
.tick { font: 11px var(--mono); color: var(--dim); white-space: nowrap; overflow: visible; }

/* Deux colonnes : IP et bans */
.pair { display: grid; grid-template-columns: 1fr; gap: 56px; }
@media (min-width: 760px) { .pair { grid-template-columns: 1fr 1fr; gap: 48px; } }

/* Cadres défilants : dix lignes visibles */
.scroll { max-height: calc(var(--row) * 11); overflow-y: auto; }
table { width: 100%; border-collapse: collapse; font-size: 14px; }
th, td { height: var(--row); padding: 0; text-align: left; border-bottom: 1px solid var(--line); white-space: nowrap; }
th { position: sticky; top: 0; z-index: 1; background: var(--bg); color: var(--dim); font-weight: 500; font-size: 12px; }
td.n, th.n { text-align: right; font-variant-numeric: tabular-nums; }
td.mono { font: 13px var(--mono); }
a.ipl { font: 13px var(--mono); text-decoration: none; color: var(--text); }
a.ipl:hover { text-decoration: underline; text-underline-offset: 3px; }
.status { display: inline-flex; align-items: center; gap: 8px; color: var(--muted); font-size: 13px; }
.status::before { content: ""; width: 6px; height: 6px; border-radius: 50%; background: var(--accent); }
.status.none { color: var(--dim); }
.status.none::before { background: transparent; border: 1px solid var(--dim); }
.ban { color: var(--text); font-weight: 600; }

/* Liste des bans */
.list { list-style: none; margin: 0; padding: 0; }
.list li { display: grid; grid-template-columns: 1fr 1.3fr auto; gap: 16px; align-items: center;
           height: var(--row); border-bottom: 1px solid var(--line); font-size: 14px; }
.list .why { color: var(--dim); font-size: 13px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.list .dur { color: var(--dim); font-size: 13px; text-align: right; font-variant-numeric: tabular-nums; }

.barh { display: block; width: 120px; height: 6px; background: var(--line); border-radius: 3px; }
.barh i { display: block; height: 100%; background: var(--accent); border-radius: 3px; }
.map { margin: 0; }
.map svg { display: block; width: 100%; height: auto; }
.map .land { fill: var(--field); stroke: var(--line); stroke-width: .3; stroke-linejoin: round; }
.map .grat { stroke: var(--line); stroke-width: .12; fill: none; }
.map circle { fill: var(--accent); fill-opacity: .8; stroke: var(--bg); stroke-width: .25; }
.map circle:hover { fill-opacity: 1; stroke: var(--text); }
pre.conf { margin: 0; padding: 16px; background: var(--field); border: 1px solid var(--line); border-radius: 6px;
           font: 13px/1.6 var(--mono); overflow-x: auto; white-space: pre; }
.count { color: var(--dim); font-size: 12px; margin: 12px 0 0; }
.msg { color: var(--dim); font-size: 14px; margin: 16px 0; }
.msg.err { color: var(--muted); }

@media (max-width: 600px) {
  main { padding: 32px 18px 72px; }
  .summary { font-size: 20px; }
  th.hide, td.hide { display: none; }
  form.top label, select, input[name="ip"] { width: 100%; min-width: 0; }
  .pf { width: 100%; }
  .pf input { flex: 1; min-width: 0; }
  .list li { grid-template-columns: 1fr auto; }
  .list .why { display: none; }
}
@media (prefers-reduced-motion: reduce) { * { transition: none !important; animation: none !important; } }
"""


def esc(v):
    return html.escape(str(v), quote=True)


def _is_day(theme):
    return theme == "jour"


def _qs(params):
    return urlencode({k: v for k, v in params.items() if v not in ("", None, "0", 0)})


def _url(path, params):
    qs = _qs(params)
    return f"{path}?{qs}" if qs else path


def _hidden(params, exclude=()):
    return "".join(
        f'<input type="hidden" name="{esc(k)}" value="{esc(v)}">'
        for k, v in params.items()
        if k not in exclude and v not in ("", None, "0", 0)
    )


def _ip_link(ip, theme=""):
    day = "&theme=jour" if _is_day(theme) else ""
    return f'<a class="ipl" href="/ip?ip={quote(str(ip), safe="")}{day}">{esc(ip)}</a>'


def _page(title, active, body, stamp, theme="", toggle="/", err=False):
    recap = ' class="on"' if active == "recap" else ""
    ipcls = ' class="on"' if active == "ip" else ""
    geocls = ' class="on"' if active == "geo" else ""
    stamp_cls = "stamp err" if err else "stamp"
    cls = ' class="jour"' if _is_day(theme) else ""
    nav_params = {"theme": "jour" if _is_day(theme) else ""}
    sun = (
        '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4"/>'
        '<path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2'
        'M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>'
    )
    moon = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></svg>'
    # Le logo montre le mode vers lequel le bouton bascule
    label = moon + "Mode nuit" if _is_day(theme) else sun + "Mode jour"
    return (
        f'<!DOCTYPE html><html lang="fr"{cls}><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{esc(title)}</title><style>{CSS}</style></head><body><main>"
        '<header class="head"><nav class="nav"><h1>Dashboard Revers Proxy</h1>'
        f'<a href="{esc(_url("/", nav_params))}"{recap}>Récap</a>'
        f'<a href="{esc(_url("/ip", nav_params))}"{ipcls}>Détail IP</a>'
        f'<a href="{esc(_url("/geo", nav_params))}"{geocls}>Géo</a></nav>'
        f'<div class="side"><span class="{stamp_cls}">{esc(stamp)}</span>'
        f'<a class="theme" href="{esc(toggle)}">{label}</a></div></header>'
        f"{body}</main></body></html>"
    )


def render_chart(pairs):
    if not pairs:
        return '<p class="msg">Aucune donnée pour cette période.</p>'
    mx = max(v for _, v in pairs) or 1
    n = len(pairs)
    every = max(1, -(-n // 8))
    bars, ticks = [], []
    for i, (label, v) in enumerate(pairs):
        day, _, hour = label.partition(":")
        day_s = day.replace("/", " ")
        height = max(2.0, round(v / mx * 100, 1))
        cls = "bar hot" if v == mx else "bar"
        tip = f"{day_s} · {hour} h — {v} requête{'s' if v > 1 else ''}"
        bars.append(f'<div class="{cls}" style="height:{height}%" data-tip="{esc(tip)}"></div>')
        text = ""
        if i % every == 0:
            text = day[:6] if hour == "00" else f"{hour} h"
        ticks.append(f'<div class="tick">{esc(text)}</div>')
    grid = f"grid-template-columns:repeat({n},1fr)"
    peak_i = next(i for i, p in enumerate(pairs) if p[1] == mx)
    pk_day, _, pk_hour = pairs[peak_i][0].partition(":")
    peak = f"Pic : {mx} requête{'s' if mx > 1 else ''} à {pk_hour} h, le {pk_day.replace('/', ' ')}"
    return (
        f'<div class="chart" style="{grid}">{"".join(bars)}</div>'
        f'<div class="axis" style="{grid}">{"".join(ticks)}</div>'
        f'<p class="sub" style="margin:12px 0 0">{esc(peak)}</p>'
    )


def render_index(d, p):
    theme = p.get("theme", "")
    L, cs = d["logs"], d["crowdsec"]
    err = L["status_classes"].get("4xx", 0) + L["status_classes"].get("5xx", 0)
    bans_n = "?" if cs["error"] else len(cs["decisions"])
    banned = {x.get("value") for x in cs["decisions"]}
    errs = dict(L["errors_by_ip"])
    susp = dict(L["suspicious_by_ip"])

    zone_opts = '<option value="">Toutes</option>' + "".join(
        f'<option value="{esc(z)}"{" selected" if z == p["zone"] else ""}>{esc(z)} ({n})</option>'
        for z, n in d["zones"]
    )
    cls_labels = [("", "Tous"), ("2xx", "2xx"), ("3xx", "3xx"), ("4xx", "4xx"), ("5xx", "5xx")]
    cls_opts = "".join(
        f'<option value="{v}"{" selected" if v == p["cls"] else ""}>{t}</option>' for v, t in cls_labels
    )
    top = (
        '<form class="top" method="get">'
        f'{_hidden(p, exclude=("zone", "cls", "ip", "lan"))}'
        f'<label>Zone<select name="zone">{zone_opts}</select></label>'
        f'<label>Statut<select name="cls">{cls_opts}</select></label>'
        f'<label>IP exacte<input class="mono" name="ip" value="{esc(p["ip"])}" placeholder="203.0.113.5" autocomplete="off"></label>'
        f'{lan_box(p)}<button type="submit">Appliquer</button></form>'
    )

    ban_mark = ' class="ban"' if not cs["error"] else ""
    summary = (
        f'<p class="summary"><b>{L["lines_parsed"]}</b> requêtes sur <b>{L["lines_total"]}</b>, '
        f'<b>{err}</b> erreurs, <b>{len(L["suspicious_by_ip"])}</b> IP qui sondent des chemins, '
        f'<span{ban_mark}><b>{esc(bans_n)}</b> bans actifs</span>.</p>'
    )

    periods = [("1", "1 h"), ("6", "6 h"), ("24", "24 h"), ("all", "Tout")]
    current = p["hours"] or "0"
    seg = "".join(
        f'<a{" class=\"on\"" if current == h else ""} href="{esc(_url("/", {**p, "hours": h}))}">{t}</a>'
        for h, t in periods
    )
    chart = (
        '<section><div class="sec-head"><h2>Requêtes par heure</h2>'
        f'<div class="seg">{seg}</div></div>{render_chart(L["per_hour"])}</section>'
    )

    # IP actives
    ipf = p["ipf"].lower()
    rows = [r for r in L["top_ips"] if not ipf or ipf in r[0].lower()]
    clear = (
        f'<a class="clear" href="{esc(_url("/", {**p, "ipf": ""}))}">effacer</a>' if p["ipf"] else ""
    )
    ip_form = (
        '<form class="pf" method="get">'
        f'{_hidden(p, exclude=("ipf",))}'
        f'<input class="mono" name="ipf" value="{esc(p["ipf"])}" placeholder="Filtrer les IP" autocomplete="off" aria-label="Filtrer les IP">'
        f'<button type="submit">Filtrer</button>{clear}</form>'
    )
    if not L["top_ips"]:
        ip_body = '<p class="msg">Aucune requête pour ces filtres.</p>'
    elif not rows:
        ip_body = '<p class="msg">Aucune IP ne correspond au filtre.</p>'
    else:
        trs = "".join(
            "<tr>"
            f"<td>{_ip_link(ip, theme)}</td>"
            f'<td class="n">{n}</td>'
            f'<td class="n">{errs.get(ip, 0)}</td>'
            f'<td class="n">{susp.get(ip, 0)}</td>'
            '<td class="hide">'
            + ('<span class="status">banni</span>' if ip in banned else '<span class="status none">non</span>')
            + "</td></tr>"
            for ip, n in rows
        )
        ip_body = (
            '<div class="scroll"><table><thead><tr><th>IP</th><th class="n">Requêtes</th>'
            '<th class="n">Erreurs</th><th class="n">Scans</th><th class="hide">CrowdSec</th></tr></thead>'
            f"<tbody>{trs}</tbody></table></div>"
            f'<p class="count">{len(rows)} IP{" · filtre actif" if ipf else ""}</p>'
        )
    ips = (
        '<div><div class="sec-head"><h2>IP les plus actives</h2>'
        f"{ip_form}</div>{ip_body}</div>"
    )

    # Bans
    banf = p["banf"].lower()
    if cs["error"]:
        bans_body = f'<p class="msg err">CrowdSec injoignable : {esc(cs["error"])}</p>'
        bans_count = ""
    elif not cs["decisions"]:
        bans_body = '<p class="msg">Aucun ban actif.</p>'
        bans_count = ""
    else:
        matched = [
            x for x in cs["decisions"]
            if not banf
            or banf in str(x.get("value", "")).lower()
            or banf in str(x.get("scenario", "")).lower()
        ]
        if not matched:
            bans_body = '<p class="msg">Aucun ban ne correspond au filtre.</p>'
            bans_count = ""
        else:
            items = "".join(
                f'<li>{_ip_link(x.get("value", ""), theme)}'
                f'<span class="why">{esc(x.get("scenario") or "—")}</span>'
                f'<span class="dur">{esc(x.get("duration") or "")}</span></li>'
                for x in matched[:BANS_SHOWN]
            )
            bans_body = f'<ul class="list">{items}</ul>'
            txt = f"{len(matched)} ban{'s' if len(matched) > 1 else ''}"
            if banf:
                txt += " · filtre actif"
            if len(matched) > BANS_SHOWN:
                txt += f" · {BANS_SHOWN} affichés, affine le filtre pour le reste"
            bans_count = f'<p class="count">{esc(txt)}</p>'
    bans_form = (
        '<form class="pf" method="get">'
        f'{_hidden(p, exclude=("banf",))}'
        f'<input name="banf" value="{esc(p["banf"])}" placeholder="Filtrer (IP, scénario)" autocomplete="off" aria-label="Filtrer les bans">'
        '<button type="submit">Filtrer</button></form>'
    )
    bans = (
        '<div><div class="sec-head"><h2>Bans actifs <span class="dim">· tous domaines</span></h2>'
        f'{bans_form}</div><div class="scroll">{bans_body}</div>{bans_count}</div>'
    )

    lists = f'<section class="pair">{ips}{bans}</section>'
    body = top + summary + chart + lists
    stamp = d["generated_at"] + (" · CrowdSec KO" if cs["error"] else "")
    toggle = _url("/", {**p, "theme": "" if _is_day(theme) else "jour"})
    return _page("Reverse proxy", "recap", body, stamp, theme=theme, toggle=toggle,
                 err=bool(cs["error"]))


def render_detail(d, ip, theme=""):
    toggle = _url("/ip", {"ip": ip, "theme": "" if _is_day(theme) else "jour"})
    lookup = (
        '<form class="top" method="get" action="/ip">'
        f'{_hidden({"theme": theme})}'
        f'<label>Adresse IP<input class="mono" name="ip" value="{esc(ip)}" placeholder="203.0.113.5" autocomplete="off"></label>'
        '<button type="submit">Voir</button></form>'
    )
    if not ip:
        body = lookup + '<p class="msg">Saisis une IP, ou clique sur une IP depuis le récap.</p>'
        return _page("Détail IP", "ip", body, "", theme=theme, toggle=toggle)

    if d is None:
        body = lookup + '<p class="msg err">Données indisponibles.</p>'
        return _page("Détail IP", "ip", body, "", theme=theme, toggle=toggle, err=True)

    cs = d["crowdsec"]
    st = d["statuses"]
    e45 = sum(v for k, v in st.items() if k[:1] in ("4", "5"))
    summary = (
        f'<p class="summary"><span class="mono" style="font-size:20px">{esc(d["ip"])}</span><br>'
        f'<b>{d["total"]}</b> requêtes, <b>{e45}</b> erreurs, <b>{d["suspicious"]}</b> chemins de scan.</p>'
    )
    if cs["error"]:
        verdict = f'<p class="msg err">CrowdSec injoignable : {esc(cs["error"])}</p>'
    elif cs["bans"]:
        b = cs["bans"][0]
        verdict = (
            '<p class="msg"><span class="status">Banni</span> · '
            f'{esc(b.get("scenario") or "scénario inconnu")} · {esc(b.get("duration") or "durée inconnue")}</p>'
        )
    else:
        verdict = '<p class="msg"><span class="status none">Aucun ban actif</span></p>'

    geo = d.get("geo")
    if geo:
        where = ", ".join(x for x in (geo.get("city"), geo.get("country")) if x) or geo.get("cc", "")
        coords = ""
        if geo.get("lat") is not None and geo.get("lon") is not None:
            coords = f' · {geo["lat"]:.2f}, {geo["lon"]:.2f}'
        verdict += f'<p class="msg">Localisation : {esc(where)} ({esc(geo.get("cc", ""))}){esc(coords)}</p>'
        if d.get("geo_attr"):
            verdict += f'<p class="count">{esc(d["geo_attr"])}</p>'
    elif not d.get("geo_ok", True):
        verdict += '<p class="msg">Localisation indisponible : base GeoIP absente.</p>'
    else:
        verdict += '<p class="msg">Localisation inconnue pour cette IP.</p>'

    if not d["total"]:
        body = lookup + summary + verdict + '<p class="msg">Aucune requête pour cette IP dans les logs analysés.</p>'
        return _page("Détail IP", "ip", body, d["generated_at"], theme=theme, toggle=toggle)

    zones = "".join(f'<tr><td class="mono">{esc(z)}</td><td class="n">{n}</td></tr>' for z, n in d["zones"])
    paths = "".join(f'<tr><td class="mono">{esc(p)}</td><td class="n">{n}</td></tr>' for p, n in d["paths"])
    recent = "".join(
        "<tr>"
        f'<td class="mono">{esc(r["time"])}</td>'
        f"<td>{esc(r['zone'])}</td>"
        f"<td>{esc(r['method'])}</td>"
        f'<td class="mono">{esc(r["path"])}</td>'
        f'<td class="n{" ban" if r["status"][:1] in ("4", "5") else ""}">{esc(r["status"])}</td>'
        "</tr>"
        for r in d["recent"]
    )
    body = (
        lookup + summary + verdict
        + '<section><div class="sec-head"><h2>Activité</h2></div>' + render_chart(d["per_hour"]) + "</section>"
        + '<section class="pair"><div><div class="sec-head"><h2>Zones touchées</h2></div>'
        + '<div class="scroll"><table><thead><tr><th>Zone</th><th class="n">Requêtes</th></tr></thead>'
        + f"<tbody>{zones}</tbody></table></div></div>"
        + '<div><div class="sec-head"><h2>Chemins demandés</h2></div>'
        + '<div class="scroll"><table><thead><tr><th>Chemin</th><th class="n">Requêtes</th></tr></thead>'
        + f"<tbody>{paths}</tbody></table></div></div></section>"
        + '<section><div class="sec-head"><h2>Requêtes récentes</h2><span class="dim">50 dernières</span></div>'
        + '<div class="scroll"><table><thead><tr><th>Heure</th><th>Zone</th><th>Méthode</th><th>Chemin</th>'
        + '<th class="n">Statut</th></tr></thead>'
        + f"<tbody>{recent}</tbody></table></div></section>"
    )
    stamp = d["generated_at"] + (" · CrowdSec KO" if cs["error"] else "")
    return _page("Détail IP", "ip", body, stamp, theme=theme, toggle=toggle, err=bool(cs["error"]))


def render_geo(d, p):
    theme = p.get("theme", "")
    toggle = _url("/geo", {**p, "theme": "" if _is_day(theme) else "jour"})
    stamp = d["generated_at"] + (" · CrowdSec KO" if d["crowdsec_error"] else "")
    err = bool(d["crowdsec_error"])

    zone_opts = '<option value="">Toutes</option>' + "".join(
        f'<option value="{esc(z)}"{" selected" if z == p["zone"] else ""}>{esc(z)} ({n})</option>'
        for z, n in d["zones"]
    )
    cls_labels = [("", "Tous"), ("2xx", "2xx"), ("3xx", "3xx"), ("4xx", "4xx"), ("5xx", "5xx")]
    cls_opts = "".join(
        f'<option value="{v}"{" selected" if v == p["cls"] else ""}>{t}</option>' for v, t in cls_labels
    )
    top = (
        '<form class="top" method="get" action="/geo">'
        f'{_hidden(p, exclude=("zone", "cls", "lan"))}'
        f'<label>Zone<select name="zone">{zone_opts}</select></label>'
        f'<label>Statut<select name="cls">{cls_opts}</select></label>'
        f'{lan_box(p)}<button type="submit">Appliquer</button></form>'
    )

    if not d["db_ok"]:
        files = d.get("db_dir_files")
        if files is None:
            listing = f"Le dossier {d.get('db_dir', '')} n'existe pas dans le conteneur."
        elif not files:
            listing = f"Le dossier {d.get('db_dir', '')} existe mais il est vide."
        else:
            listing = f"Contenu de {d.get('db_dir', '')} : {', '.join(files)}."
        found = "présent" if d.get("db_exists") else "introuvable"
        body = top + (
            '<p class="msg err">Base GeoIP inutilisable. Fichier attendu : '
            f'{esc(d.get("db_path", ""))} ({found}). {esc(listing)}</p>'
            f'<p class="msg">{esc(d.get("download", {}).get("message", ""))}</p>'
            '<p class="msg">La base DB-IP Lite se télécharge toute seule au démarrage. '
            "Recharge la page dans quelques minutes. Si ça échoue, le message ci-dessus indique la cause.</p>"
        ) + render_block_form(theme)
        return _page("Géo", "geo", body, stamp, theme=theme, toggle=toggle, err=err)

    if not d["top_ips"]:
        body = top + '<p class="msg">Aucune requête pour ces filtres.</p>' + render_block_form(theme)
        return _page("Géo", "geo", body, stamp, theme=theme, toggle=toggle, err=err)

    n_countries = len(d["countries"])
    cc_filter = ""
    if d.get("country"):
        names = {r["cc"]: r["name"] for r in d["countries"]}
        cc_filter = (
            f'<p class="msg">Filtre pays : <b>{esc(names.get(d["country"], d["country"]))}</b> · '
            f'<a href="{esc(_url("/geo", {**p, "country": ""}))}">afficher tous les pays</a></p>'
        )
    summary = (
        f'<p class="summary"><b>{n_countries}</b> pays pour <b>{d["ip_count"]}</b> IP, '
        f'<b>{d["unlocated"]}</b> sans localisation.</p>'
    )

    periods = [("1", "1 h"), ("6", "6 h"), ("24", "24 h"), ("all", "Tout")]
    current = p["hours"] or "0"
    seg = "".join(
        f'<a{" class=\"on\"" if current == h else ""} href="{esc(_url("/geo", {**p, "hours": h}))}">{t}</a>'
        for h, t in periods
    )
    period_bar = f'<div class="seg" style="margin-top:40px">{seg}</div>'

    country_rows = "".join(
        "<tr>"
        f'<td><a href="{esc(_url("/geo", {**p, "country": r["cc"]}))}">{esc(r["name"])}</a> '
        f'<span class="dim">{esc(r["cc"])}</span></td>'
        f'<td class="n">{r["requests"]}</td>'
        f'<td class="hide"><span class="barh"><i style="width:{min(100, r["share"])}%"></i></span></td>'
        f'<td class="n">{r["ips"]}</td>'
        f'<td class="n">{r["scans"]}</td>'
        f'<td class="n hide">{r["bans"]}</td>'
        "</tr>"
        for r in d["countries"]
    )
    countries = (
        '<section><div class="sec-head"><h2>Pays</h2></div>'
        '<div class="scroll"><table><thead><tr><th>Pays</th><th class="n">Requêtes</th>'
        '<th class="hide">Part</th><th class="n">IP</th><th class="n">Scans</th>'
        '<th class="n hide">Bans</th></tr></thead>'
        f"<tbody>{country_rows}</tbody></table></div></section>"
    )

    city_rows = "".join(
        "<tr>"
        f'<td>{esc(c["city"])} <span class="dim">{esc(c["country"])}</span></td>'
        f'<td class="n">{c["requests"]}</td>'
        "</tr>"
        for c in d["cities"]
    ) or '<tr><td class="dim">Aucune ville connue</td><td></td></tr>'
    cities = (
        '<div><div class="sec-head"><h2>Villes</h2></div>'
        '<div class="scroll"><table><thead><tr><th>Ville</th><th class="n">Requêtes</th></tr></thead>'
        f"<tbody>{city_rows}</tbody></table></div></div>"
    )

    ip_rows = "".join(
        "<tr>"
        f"<td>{_ip_link(r['ip'], theme)}</td>"
        f'<td class="mono">{esc(r["cc"])}</td>'
        f'<td class="n">{r["requests"]}</td>'
        f'<td class="n">{r["scans"]}</td>'
        '<td class="hide">'
        + ('<span class="status">banni</span>' if r["banned"] else '<span class="status none">non</span>')
        + "</td></tr>"
        for r in d["top_ips"]
    )
    ips = (
        '<div><div class="sec-head"><h2>IP les plus actives</h2></div>'
        '<div class="scroll"><table><thead><tr><th>IP</th><th>Pays</th><th class="n">Requêtes</th>'
        '<th class="n">Scans</th><th class="hide">CrowdSec</th></tr></thead>'
        f"<tbody>{ip_rows}</tbody></table></div></div>"
    )

    attribution = f'<p class="count">{esc(d.get("geo_attr", ""))}</p>' if d.get("geo_attr") else ""
    body = (
        top + cc_filter + summary + period_bar + render_map(d["points"], p) + countries
        + f'<section class="pair">{cities}{ips}</section>'
        + render_scan_form(d, theme)
        + render_block_form(theme)
        + attribution
    )
    return _page("Géo", "geo", body, stamp, theme=theme, toggle=toggle, err=err)


def render_map(points, base=None):
    """Carte du monde en SVG inline : un cercle par ville, rayon selon les requêtes."""
    grat = []
    for x in range(0, 361, 30):
        grat.append(f"M{x} 0V180")
    for y in range(0, 181, 30):
        grat.append(f"M0 {y}H360")
    if not points:
        plot = ""
    else:
        mx = max(p["requests"] for p in points) or 1
        dots = []
        for p in sorted(points, key=lambda p: p["requests"]):  # petits points en dernier, visibles
            x = p["lon"] + 180
            y = 90 - p["lat"]
            r = 0.9 + 3.6 * math.sqrt(p["requests"] / mx)
            tip = f'{p["label"]} · {p["requests"]} requête{"s" if p["requests"] > 1 else ""}'
            href = esc(_url("/geo", {**(base or {}), "country": p["cc"]}))
            dots.append(
                f'<a href="{href}"><circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}"><title>{esc(tip)}</title></circle></a>'
            )
        plot = "".join(dots)
    return (
        '<section><div class="sec-head"><h2>Carte</h2>'
        '<span class="dim">villes géolocalisées</span></div>'
        '<figure class="map" style="margin:0">'
        '<svg viewBox="0 0 360 180" role="img" aria-label="Carte des requêtes par ville">'
        f'<path class="land" d="{WORLD_PATH}"/>'
        f'<path class="grat" d="{"".join(grat)}"/>'
        f"{plot}</svg></figure></section>"
    )


NGINX_MMDB = "/data/goaccess/geoip/GeoLite2-Country.mmdb"  # chemin lu par NPMplus (image zoeyvid/npmplus)


def nginx_geo_block(codes, mmdb=NGINX_MMDB):
    """Texte nginx de blocage par pays. Aucune écriture : l'utilisateur le colle lui-même."""
    lines = [
        "# Blocage par pays, généré par le dashboard. Rien n'est appliqué automatiquement.",
        "# 1) Bloc http, dans /opt/npmplus/custom_nginx/http_top.conf (NGINX_LOAD_GEOIP2_MODULE=true requis).",
        f"geoip2 {mmdb} {{",
        "    $geoip2_country_code country iso_code;",
        "}",
        "",
        "map $geoip2_country_code $geo_blocked {",
        "    default 0;",
    ]
    lines += [f"    {c} 1;" for c in codes]
    lines += [
        "}",
        "",
        "# 2) Onglet Advanced de l'hôte (ou custom_nginx/server_proxy.conf pour tous les hôtes) :",
        "if ($geo_blocked) {",
        "    return 403;",
        "}",
    ]
    return "\n".join(lines) + "\n"


def render_block_form(theme=""):
    return (
        '<section><div class="sec-head"><h2>Blocage par pays</h2>'
        '<span class="dim">config nginx à copier</span></div>'
        '<form class="top" method="get" action="/geo/config" style="margin-top:0">'
        f'{_hidden({"theme": theme})}'
        '<label>Codes pays à bloquer<input class="mono" name="c" placeholder="CN RU KP" autocomplete="off"></label>'
        '<button type="submit">Générer la config nginx</button></form></section>'
    )


def render_geo_config(codes, invalid, theme=""):
    toggle = _url("/geo/config", {"c": ",".join(codes), "theme": "" if _is_day(theme) else "jour"})
    back = _url("/geo", {"theme": theme})
    if not codes:
        body = (
            '<p class="summary">Aucun pays à bloquer.</p>'
            f'<p class="msg">Saisis des codes ISO à deux lettres (ex. CN, RU, KP). '
            f'<a href="{esc(back)}">Retour à la page Géo</a></p>'
        )
        return _page("Config nginx", "geo", body, "", theme=theme, toggle=toggle)
    bad = ""
    if invalid:
        bad = f'<p class="msg err">Codes ignorés (format ISO à deux lettres attendu) : {esc(", ".join(invalid))}</p>'
    body = (
        f'<p class="summary">Blocage de <b>{len(codes)}</b> pays : {esc(", ".join(codes))}.</p>'
        + bad
        + '<section><div class="sec-head"><h2>Configuration nginx</h2></div>'
        + f'<pre class="conf">{esc(nginx_geo_block(codes))}</pre></section>'
        + '<section><div class="sec-head"><h2>Avant de coller</h2></div>'
        + '<p class="msg">Dans NPMplus, mets NGINX_LOAD_GEOIP2_MODULE=true et monte la base dans '
        + "/data/goaccess/geoip/ sous le nom indiqué. Le blocage se base sur l'IP de connexion "
        + "($remote_addr) : derrière un autre relais, elle peut être celle du relais.</p>"
        + f'<p class="msg"><a href="{esc(back)}">Retour à la page Géo</a></p></section>'
    )
    return _page("Config nginx", "geo", body, "", theme=theme, toggle=toggle)


def render_scan_form(d, theme=""):
    """Pays qui sondent le site (scans), avec une case par pays : la config est générée pour les cases cochées."""
    rows = sorted((r for r in d.get("countries", []) if r.get("scans", 0) > 0),
                  key=lambda r: r["scans"], reverse=True)[:30]
    head = '<section><div class="sec-head"><h2>Pays qui sondent le site</h2><span class="dim">cocher pour bloquer</span></div>'
    if not rows:
        return head + '<p class="msg">Aucun pays avec des chemins de scan pour ces filtres.</p></section>'
    trs = "".join(
        "<tr>"
        f'<td><label style="flex-direction:row;align-items:center;gap:8px">'
        f'<input type="checkbox" name="c" value="{esc(r["cc"])}" style="min-height:0"> '
        f'{esc(r["name"])} <span class="dim">{esc(r["cc"])}</span></label></td>'
        f'<td class="n">{r["scans"]}</td>'
        f'<td class="n hide">{r["requests"]}</td>'
        f'<td class="n hide">{r["bans"]}</td>'
        "</tr>"
        for r in rows
    )
    return (
        head
        + '<form method="get" action="/geo/config">'
        + f'{_hidden({"theme": theme})}'
        + '<div class="scroll"><table><thead><tr><th>Pays</th><th class="n">Scans</th>'
        + '<th class="n hide">Requêtes</th><th class="n hide">Bans</th></tr></thead>'
        + f"<tbody>{trs}</tbody></table></div>"
        + '<p style="margin-top:16px"><button type="submit">Générer la config pour les pays cochés</button></p>'
        + "</form></section>"
    )


def lan_box(p):
    """Case « Masquer le LAN » : envoie lan=hide quand elle est cochée."""
    checked = "" if p.get("lan") == "show" else " checked"
    # Décochée, la case n'envoie rien : le champ caché « show » garantit lan=show dans ce cas.
    return (
        '<label style="flex-direction:row;align-items:center;gap:8px;min-height:36px">'
        '<input type="hidden" name="lan" value="show">'
        f'<input type="checkbox" name="lan" value="hide"{checked} style="min-height:0"> Masquer le LAN</label>'
    )
