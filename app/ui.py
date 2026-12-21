"""Rendu HTML côté serveur : aucun JavaScript.

Toutes les valeurs issues des logs passent par esc() avant insertion.
"""
import html
from urllib.parse import quote, urlencode

BANS_SHOWN = 300

CSS = """
/* Thème « Ocean Depths » (theme-factory) : navy profond, crème, teal, seafoam */
:root { --bg:#1a2332; --surface:#1f2b3f; --text:#f1faee; --muted:#a8dadc; --line:#2d3b52;
        --ban:#a8dadc; --accent:#2d8b8b; --bar:rgba(168,218,220,0.30);
        --mono: ui-monospace, "SFMono-Regular", Menlo, Consolas, monospace;
        --sans: "DejaVu Sans", system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; }
* { box-sizing: border-box; }
body { margin:0; background:var(--bg); color:var(--text); font:15px/1.5 var(--sans); }
main { max-width:880px; margin:0 auto; padding:40px 24px 80px; }
a { color:var(--text); }
.head { display:flex; justify-content:space-between; align-items:baseline; gap:16px; flex-wrap:wrap; }
.nav { display:flex; align-items:baseline; gap:20px; flex-wrap:wrap; }
.nav h1 { margin:0; font-size:18px; font-weight:600; }
.nav a { color:var(--muted); text-decoration:none; font-size:14px; }
.nav a.on { color:var(--text); font-weight:600; }
.stamp { color:var(--muted); font:12px var(--mono); }
.stamp.err { color:var(--ban); }
form.top { display:flex; flex-wrap:wrap; align-items:flex-end; gap:12px 20px; margin:24px 0 0; padding-bottom:20px; border-bottom:1px solid var(--line); }
label { display:flex; flex-direction:column; gap:4px; color:var(--muted); font-size:12px; }
input, select, button { font:14px var(--sans); color:var(--text); background:var(--surface); border:1px solid var(--line); border-radius:4px; padding:6px 8px; min-width:140px; }
input.mono { font-family:var(--mono); }
button { min-width:0; cursor:pointer; }
button:hover { border-color:var(--text); }
.summary { margin:28px 0 8px; font-size:22px; line-height:1.4; }
.summary b { font-weight:600; font-variant-numeric:tabular-nums; }
.summary .ban { color:var(--ban); font-weight:700; }
section { margin-top:40px; }
.sec-head { display:flex; justify-content:space-between; align-items:center; gap:12px; flex-wrap:wrap; margin-bottom:12px; }
h2 { margin:0; font-size:14px; font-weight:600; }
.dim { color:var(--muted); font-weight:400; }
.sub { color:var(--muted); font-size:13px; margin:0 0 10px; }
.pf { display:flex; align-items:center; gap:8px; }
.pf input { min-width:200px; }
.clear { color:var(--muted); font-size:13px; }
.seg { display:inline-block; color:var(--muted); text-decoration:none; font-size:13px; border:1px solid var(--line); padding:4px 10px; margin-left:-1px; background:var(--surface); }
.seg:first-child { border-radius:4px 0 0 4px; margin-left:0; }
.seg:last-child { border-radius:0 4px 4px 0; }
.seg.on { color:var(--text); font-weight:600; background:var(--line); }
.chart { display:grid; align-items:end; gap:2px; height:150px; border-bottom:1px solid var(--line); }
.bar { position:relative; background:var(--bar); min-height:2px; }
.bar.hot { background:var(--accent); }
.bar:hover { background:var(--text); }
.bar:hover::after { content:attr(data-tip); position:absolute; bottom:100%; left:50%; transform:translateX(-50%);
                    background:var(--text); color:var(--bg); font:12px var(--mono); padding:3px 6px; border-radius:3px;
                    white-space:nowrap; z-index:5; pointer-events:none; margin-bottom:4px; }
.ticks { display:grid; gap:2px; margin-top:6px; height:16px; }
.tick { font:11px var(--mono); color:var(--muted); white-space:nowrap; overflow:visible; }
.scroll { max-height:360px; overflow-y:auto; border-top:1px solid var(--line); }
table { width:100%; border-collapse:collapse; font-size:14px; }
th, td { padding:8px 0; text-align:left; border-bottom:1px solid var(--line); white-space:nowrap; }
th { color:var(--muted); font-weight:500; font-size:13px; position:sticky; top:0; background:var(--bg); }
td.n, th.n { text-align:right; font-variant-numeric:tabular-nums; }
td.mono { font:13px var(--mono); word-break:break-all; white-space:normal; }
td.t { font:12.5px var(--mono); color:var(--muted); }
.ban { color:var(--ban); font-weight:700; }
.dim-cell { color:var(--muted); }
a.ipl { font:13px var(--mono); text-decoration:none; border-bottom:1px solid var(--line); }
a.ipl:hover { border-bottom-color:var(--text); }
.list { list-style:none; margin:0; padding:0; }
.list li { display:grid; grid-template-columns:1fr 1.4fr auto; gap:16px; padding:8px 0; border-bottom:1px solid var(--line); align-items:baseline; font-size:14px; }
.list .why { color:var(--muted); font-size:13px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.list .dur { color:var(--muted); font-size:13px; text-align:right; font-variant-numeric:tabular-nums; }
.count { color:var(--muted); font-size:12px; margin:8px 0 0; }
.msg { color:var(--muted); font-style:italic; padding:10px 0; }
.msg.err { color:var(--ban); font-style:normal; }
@media (max-width:600px) { .summary { font-size:18px; } th.hide, td.hide { display:none; } form.top label { flex:1 1 140px; } }
"""


def esc(v):
    return html.escape(str(v), quote=True)


def _qs(params):
    return urlencode({k: v for k, v in params.items() if v not in ("", None, "0", 0)})


def _hidden(params, exclude=()):
    return "".join(
        f'<input type="hidden" name="{esc(k)}" value="{esc(v)}">'
        for k, v in params.items()
        if k not in exclude and v not in ("", None, "0", 0)
    )


def _ip_link(ip):
    return f'<a class="ipl" href="/ip?ip={quote(str(ip), safe="")}">{esc(ip)}</a>'


def _page(title, active, body, stamp, err=False):
    recap_cls = "on" if active == "recap" else ""
    ip_cls = "on" if active == "ip" else ""
    stamp_cls = "stamp err" if err else "stamp"
    return (
        '<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{esc(title)}</title><style>{CSS}</style></head><body><main>"
        '<header class="head"><nav class="nav"><h1>Reverse proxy</h1>'
        f'<a class="{recap_cls}" href="/">Récap</a>'
        f'<a class="{ip_cls}" href="/ip">Détail IP</a></nav>'
        f'<span class="{stamp_cls}">{esc(stamp)}</span></header>'
        f"{body}</main></body></html>"
    )


def render_chart(pairs):
    if not pairs:
        return '<p class="msg">Aucune donnée pour cette période.</p>'
    mx = max(v for _, v in pairs) or 1
    n = len(pairs)
    every = max(1, -(-n // 8))  # une étiquette toutes les ~8 barres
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
    peak = f"Pic : {mx} requête{'s' if mx > 1 else ''} à {pk_hour} h ({pk_day.replace('/', ' ')})"
    return (
        f'<div class="chart" style="{grid}">{"".join(bars)}</div>'
        f'<div class="ticks" style="{grid}">{"".join(ticks)}</div>'
        f'<p class="sub">{esc(peak)}</p>'
    )


def render_index(d, p):
    L, cs = d["logs"], d["crowdsec"]
    err = L["status_classes"].get("4xx", 0) + L["status_classes"].get("5xx", 0)
    bans_n = "?" if cs["error"] else len(cs["decisions"])
    banned = {x.get("value") for x in cs["decisions"]}
    errs = dict(L["errors_by_ip"])
    susp = dict(L["suspicious_by_ip"])

    # Filtres généraux (serveur)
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
        f'{_hidden(p, exclude=("zone", "cls", "ip"))}'
        f'<label>Zone<select name="zone">{zone_opts}</select></label>'
        f'<label>Statut<select name="cls">{cls_opts}</select></label>'
        f'<label>IP exacte<input class="mono" name="ip" value="{esc(p["ip"])}" placeholder="203.0.113.5" autocomplete="off"></label>'
        '<button type="submit">Appliquer</button></form>'
    )

    summary = (
        '<p class="summary">'
        f"<b>{L['lines_parsed']}</b> requêtes sur <b>{L['lines_total']}</b>, "
        f"<b>{err}</b> erreurs, <b>{len(L['suspicious_by_ip'])}</b> IP qui sondent des chemins, "
        f'<b class="{"ban" if not cs["error"] else ""}">{esc(bans_n)}</b> bans actifs.</p>'
    )

    # Graphe : période dans le cadre du graphe (liens, sans JS)
    periods = [("1", "1 h"), ("6", "6 h"), ("24", "24 h"), ("0", "Tout")]
    current = p["hours"] or "0"
    seg = "".join(
        f'<a class="seg{" on" if current == h else ""}" href="/?{_qs({**p, "hours": h})}">{t}</a>'
        for h, t in periods
    )
    chart = (
        '<section><div class="sec-head"><h2>Requêtes par heure</h2>'
        f'<div>{seg}</div></div>{render_chart(L["per_hour"])}</section>'
    )

    # IP actives : filtre propre au cadre, défilement CSS
    ipf = p["ipf"].lower()
    rows = [r for r in L["top_ips"] if not ipf or ipf in r[0].lower()]
    clear = f'<a class="clear" href="/?{_qs({**p, "ipf": ""})}">effacer</a>' if p["ipf"] else ""
    ip_form = (
        '<form class="pf" method="get">'
        f'{_hidden(p, exclude=("ipf",))}'
        f'<input class="mono" name="ipf" value="{esc(p["ipf"])}" placeholder="Filtrer les IP…" autocomplete="off">'
        f'<button type="submit">Filtrer</button>{clear}</form>'
    )
    if not L["top_ips"]:
        ip_body = '<p class="msg">Aucune requête pour ces filtres.</p>'
    elif not rows:
        ip_body = '<p class="msg">Aucune IP ne correspond au filtre.</p>'
    else:
        trs = "".join(
            "<tr>"
            f"<td>{_ip_link(ip)}</td>"
            f'<td class="n">{n}</td>'
            f'<td class="n">{errs.get(ip, 0)}</td>'
            f'<td class="n">{susp.get(ip, 0)}</td>'
            + (f'<td class="ban hide">banni</td>' if ip in banned else '<td class="dim-cell hide">—</td>')
            + "</tr>"
            for ip, n in rows
        )
        ip_body = (
            '<div class="scroll"><table><tr><th>IP</th><th class="n">Requêtes</th>'
            '<th class="n">Erreurs</th><th class="n">Scans</th><th class="hide">CrowdSec</th></tr>'
            f"{trs}</table></div>"
            f'<p class="count">{len(rows)} IP{" (filtre actif)" if ipf else ""}</p>'
        )
    ips = (
        '<section><div class="sec-head"><h2>IP les plus actives</h2>'
        f"{ip_form}</div>{ip_body}</section>"
    )

    # Bans : filtre propre au cadre, 300 lignes max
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
                f'<li>{_ip_link(x.get("value", ""))}'
                f'<span class="why">{esc(x.get("scenario") or "—")}</span>'
                f'<span class="dur">{esc(x.get("duration") or "")}</span></li>'
                for x in matched[:BANS_SHOWN]
            )
            bans_body = f'<ul class="list">{items}</ul>'
            txt = f"{len(matched)} ban{'s' if len(matched) > 1 else ''}"
            if banf:
                txt += " (filtre actif)"
            if len(matched) > BANS_SHOWN:
                txt += f" · {BANS_SHOWN} affichés, affine le filtre pour le reste"
            bans_count = f'<p class="count">{esc(txt)}</p>'
    bans_form = (
        '<form class="pf" method="get">'
        f'{_hidden(p, exclude=("banf",))}'
        f'<input name="banf" value="{esc(p["banf"])}" placeholder="Filtrer (IP, scénario)…" autocomplete="off">'
        '<button type="submit">Filtrer</button></form>'
    )
    bans = (
        '<section><div class="sec-head"><h2>Bans actifs <span class="dim">(tous domaines)</span></h2>'
        f"{bans_form}</div>{bans_body}{bans_count}</section>"
    )

    body = top + summary + chart + ips + bans
    stamp = d["generated_at"] + (" · CrowdSec KO" if cs["error"] else "")
    return _page("Reverse proxy", "recap", body, stamp, err=bool(cs["error"]))


def render_detail(d, ip):
    lookup = (
        '<form class="top" method="get" action="/ip">'
        f'<label>IP<input class="mono" name="ip" value="{esc(ip)}" placeholder="203.0.113.5" autocomplete="off"></label>'
        '<button type="submit">Voir</button></form>'
    )
    if not ip:
        body = lookup + '<p class="msg">Saisis une IP, ou clique sur une IP depuis le récap.</p>'
        return _page("Détail IP", "ip", body, "")

    if d is None:  # ne devrait pas arriver, garde-fou
        body = lookup + '<p class="msg err">Données indisponibles.</p>'
        return _page("Détail IP", "ip", body, "", err=True)

    cs = d["crowdsec"]
    st = d["statuses"]
    e45 = sum(v for k, v in st.items() if k[:1] in ("4", "5"))
    summary = (
        f'<p class="summary"><span class="mono">{esc(d["ip"])}</span> : '
        f"<b>{d['total']}</b> requêtes, <b>{e45}</b> erreurs, <b>{d['suspicious']}</b> chemins de scan.</p>"
    )
    if cs["error"]:
        verdict = f'<p class="msg err">CrowdSec injoignable : {esc(cs["error"])}</p>'
    elif cs["bans"]:
        b = cs["bans"][0]
        verdict = f'<p class="msg err">Banni · {esc(b.get("scenario") or "scénario inconnu")} · {esc(b.get("duration") or "durée inconnue")}</p>'
    else:
        verdict = '<p class="msg">Aucun ban actif.</p>'

    if not d["total"]:
        body = lookup + summary + verdict + '<p class="msg">Aucune requête pour cette IP dans les logs analysés.</p>'
        return _page("Détail IP", "ip", body, d["generated_at"])

    zones = "".join(
        f'<tr><td class="mono">{esc(z)}</td><td class="n">{n}</td></tr>' for z, n in d["zones"]
    )
    paths = "".join(
        f'<tr><td class="mono">{esc(p)}</td><td class="n">{n}</td></tr>' for p, n in d["paths"]
    )
    recent = "".join(
        "<tr>"
        f'<td class="t">{esc(r["time"])}</td>'
        f"<td>{esc(r['zone'])}</td>"
        f"<td>{esc(r['method'])}</td>"
        f'<td class="mono">{esc(r["path"])}</td>'
        f'<td class="{"ban" if r["status"][:1] in ("4", "5") else ""}">{esc(r["status"])}</td>'
        "</tr>"
        for r in d["recent"]
    )
    body = (
        lookup + summary + verdict
        + '<section><div class="sec-head"><h2>Activité</h2></div>' + render_chart(d["per_hour"]) + "</section>"
        + '<section><h2>Zones touchées</h2><div class="scroll"><table>'
        + f'<tr><th>Zone</th><th class="n">Requêtes</th></tr>{zones}</table></div></section>'
        + '<section><h2>Chemins demandés</h2><div class="scroll"><table>'
        + f'<tr><th>Chemin</th><th class="n">Requêtes</th></tr>{paths}</table></div></section>'
        + '<section><h2>Requêtes récentes</h2><p class="sub">Les 50 dernières, les plus récentes en premier.</p>'
        + '<div class="scroll"><table><tr><th>Heure</th><th>Zone</th><th>Méthode</th><th>Chemin</th><th>Statut</th></tr>'
        + f"{recent}</table></div></section>"
    )
    stamp = d["generated_at"] + (" · CrowdSec KO" if cs["error"] else "")
    return _page("Détail IP", "ip", body, stamp, err=bool(cs["error"]))
