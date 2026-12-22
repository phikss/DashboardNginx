"""Dashboard de sécurité pour reverse proxy (NPMplus / nginx + CrowdSec).

Aucune dépendance externe. Lecture seule : ne modifie jamais les logs ni CrowdSec.
"""
import base64
import functools
import glob
import hmac
import ipaddress
import http.server
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from collections import Counter
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

# python -I ne met pas le dossier du script dans sys.path : on l'ajoute explicitement
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import geoip  # noqa: E402
import geoupdate  # noqa: E402
import ui  # noqa: E402

PORT = int(os.environ.get("PORT", "8088"))
HOST = os.environ.get("HOST", "127.0.0.1")
LOG_GLOB = os.environ.get("LOG_GLOB", "/logs/access.log*")  # access.log et ses rotations
MAX_LINES = int(os.environ.get("MAX_LINES", "20000"))  # lignes lues par fichier
CS_URL = os.environ.get("CROWDSEC_LAPI_URL", "http://127.0.0.1:8080").rstrip("/")
CS_KEY = os.environ.get("CROWDSEC_BOUNCER_KEY", "")
DASH_USER = os.environ.get("DASH_USER", "admin")
DASH_PASSWORD = os.environ.get("DASH_PASSWORD", "")
STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
GEOIP_DB = os.environ.get("GEOIP_DB", "/geoip/dbip-city-lite.mmdb")  # base IP -> pays/ville
GEOIP_AUTO = os.environ.get("GEOIP_AUTO", "1") != "0"  # téléchargement DB-IP au démarrage
_geo_reader = None
_geo_mtime = None

# Format NPMplus (access.log) :
#   [date] domaine ip temps_reponse "METHODE /chemin HTTP/x" statut octets ...
NPM_RE = re.compile(
    r'^\[(?P<time>[^\]]+)\] (?P<zone>\S+) (?P<ip>\S+) \S+ "(?P<method>[A-Z]+) (?P<path>\S*)[^"]*" (?P<status>\d{3})'
)
# Format combined (repli) : IP ... [date] ... "METHODE /chemin" STATUT
COMBINED_RE = re.compile(
    r'^(?P<ip>\S+) .*?\[(?P<time>[^\]]+)\] .*?"(?P<method>[A-Z]+) (?P<path>\S*)[^"]*" (?P<status>\d{3})'
)

# Chemins typiques de scans automatisés
SUSPICIOUS_RE = re.compile(
    r"(\.env|\.git|wp-login|xmlrpc\.php|phpmyadmin|/\.\./|%2e%2e|\.php|/cgi-bin|/boaform|/actuator)",
    re.IGNORECASE,
)

CLS_RE = re.compile(r"^[2-5]xx$")


def tail_lines(path, limit):
    """Renvoie les `limit` dernières lignes non vides d'un fichier."""
    with open(path, "rb") as f:
        f.seek(0, os.SEEK_END)
        pos = f.tell()
        data = b""
        while pos > 0 and data.count(b"\n") <= limit:
            read = min(65536, pos)
            pos -= read
            f.seek(pos)
            data = f.read(read) + data
    lines = [l.decode("utf-8", "replace") for l in data.split(b"\n") if l.strip()]
    return lines[-limit:]


def zone_of(path):
    """Zone = domaine/proxy host, déduit du nom du fichier (proxy-host-3_access.log -> proxy-host-3)."""
    name = os.path.basename(path)
    if name.endswith(".log"):
        name = name[:-4]
    if name.endswith("_access"):
        name = name[:-7]
    return name


_file_cache = {}  # chemin -> (signature, entrées parsées)
_file_lock = threading.Lock()


def _parse_file(path, limit):
    file_zone = zone_of(path)
    entries = []
    for line in tail_lines(path, limit):
        m = NPM_RE.match(line)
        if m:
            e = m.groupdict()  # zone = domaine présent dans la ligne
        else:
            m = COMBINED_RE.match(line)
            if not m:
                continue
            e = m.groupdict()
            e["zone"] = file_zone  # repli : zone déduite du nom de fichier
        t = parse_time(e["time"])
        e["ts"] = t.timestamp() if t else 0.0  # converti une seule fois
        entries.append(e)
    return entries


def read_access(limit):
    """Entrées de tous les fichiers. Un fichier n'est reparsé que s'il a changé (taille ou date)."""
    paths = sorted(glob.glob(LOG_GLOB))
    with _file_lock:
        for stale in set(_file_cache) - set(paths):  # fichiers effacés par la rotation
            del _file_cache[stale]
    out = []
    for path in paths:
        try:
            st = os.stat(path)
        except OSError:
            continue
        sig = (st.st_size, st.st_mtime_ns, limit)
        with _file_lock:
            hit = _file_cache.get(path)
        if hit and hit[0] == sig:
            out.extend(hit[1])
            continue
        try:
            entries = _parse_file(path, limit)
        except OSError:
            continue
        with _file_lock:
            _file_cache[path] = (sig, entries)
        out.extend(entries)
    return out


_TIME_RE = re.compile(r"(\d{2})/(\w{3})/(\d{4}):(\d{2}):(\d{2}):(\d{2}) ([+-])(\d{2})(\d{2})")
_MONTHS = {m: i for i, m in enumerate(
    ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], 1)}


def parse_time(s):
    """Date du format nginx, sans strptime (beaucoup plus lent sur 20 000 lignes)."""
    m = _TIME_RE.fullmatch(s)
    if not m:
        return None
    try:
        offset = timedelta(hours=int(m[8]), minutes=int(m[9]))
        tz = timezone(offset if m[7] == "+" else -offset)
        return datetime(int(m[3]), _MONTHS[m[2]], int(m[1]), int(m[4]), int(m[5]), int(m[6]), tzinfo=tz)
    except (KeyError, ValueError):
        return None


def _is_public(ip):
    """Faux pour LAN (privé), loopback et link-local. Une IP illisible reste visible."""
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return True
    return not (a.is_private or a.is_loopback or a.is_link_local)


def apply_filters(entries, f):
    out = entries
    if f.get("public"):
        out = [e for e in out if _is_public(e["ip"])]
    if f.get("zone"):
        out = [e for e in out if e["zone"] == f["zone"]]
    if f.get("cls"):
        out = [e for e in out if e["status"][0] == f["cls"][0]]
    if f.get("ip"):
        out = [e for e in out if e["ip"] == f["ip"]]
    if f.get("hours"):
        cutoff = (datetime.now(timezone.utc) - timedelta(hours=f["hours"])).timestamp()
        out = [e for e in out if e.get("ts", 0.0) >= cutoff]
    return out


def crowdsec_decisions():
    """Décisions actives (bans) via l'API LAPI, avec la clé bouncer."""
    if not CS_KEY:
        return {"error": "CROWDSEC_BOUNCER_KEY non défini", "decisions": []}
    req = urllib.request.Request(
        CS_URL + "/v1/decisions",
        headers={"X-Api-Key": CS_KEY, "User-Agent": "nginx-sec-dashboard"},
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            data = json.loads(r.read() or b"null")
    except (urllib.error.URLError, OSError, ValueError) as e:
        return {"error": str(e), "decisions": []}
    return {"error": None, "decisions": data or []}


def hour_key(time_str):
    return time_str[:14]  # ex. 21/Dec/2026:10


def build_summary(limit, filters):
    all_entries = read_access(limit)
    zones = Counter(e["zone"] for e in all_entries)  # liste des zones, sans filtre
    entries = apply_filters(all_entries, filters)

    ips = Counter(e["ip"] for e in entries)
    paths = Counter(e["path"].split("?")[0] for e in entries)
    classes = Counter(e["status"][0] + "xx" for e in entries)
    errors_by_ip = Counter(e["ip"] for e in entries if e["status"][0] in "45")
    suspicious_by_ip = Counter(e["ip"] for e in entries if SUSPICIOUS_RE.search(e["path"]))

    # Requêtes par heure, triées chronologiquement
    hours = Counter(hour_key(e["time"]) for e in entries)
    def sort_key(k):
        try:
            return datetime.strptime(k, "%d/%b/%Y:%H")
        except ValueError:
            return datetime.min
    per_hour = sorted(hours.items(), key=lambda kv: sort_key(kv[0]))[-48:]

    return {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "filters": filters,
        "zones": zones.most_common(),
        "logs": {
            "lines_total": len(all_entries),
            "lines_parsed": len(entries),
            "status_classes": dict(classes),
            "top_ips": ips.most_common(100),
            "top_paths": paths.most_common(100),
            "errors_by_ip": errors_by_ip.most_common(100),
            "suspicious_by_ip": suspicious_by_ip.most_common(100),
            "per_hour": per_hour,
        },
        "crowdsec": crowdsec_decisions(),
    }


def build_detail(ip, limit):
    """Détail d'une IP : requêtes, zones, chemins, requêtes récentes et statut CrowdSec."""
    all_entries = read_access(limit)
    mine = [e for e in all_entries if e["ip"] == ip]

    statuses = Counter(e["status"] for e in mine)
    zones = Counter(e["zone"] for e in mine)
    paths = Counter(e["path"].split("?")[0] for e in mine)
    suspicious = sum(1 for e in mine if SUSPICIOUS_RE.search(e["path"]))
    hours = Counter(hour_key(e["time"]) for e in mine)

    def sort_key(k):
        try:
            return datetime.strptime(k, "%d/%b/%Y:%H")
        except ValueError:
            return datetime.min

    recent = [
        {"time": e["time"], "zone": e["zone"], "method": e["method"],
         "path": e["path"], "status": e["status"]}
        for e in mine[-50:]
    ][::-1]

    cs = crowdsec_decisions()
    bans = [d for d in cs["decisions"] if d.get("value") == ip]
    reader = geo_reader()

    return {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "ip": ip,
        "total": len(mine),
        "statuses": dict(statuses),
        "zones": zones.most_common(),
        "paths": paths.most_common(100),
        "suspicious": suspicious,
        "per_hour": sorted(hours.items(), key=lambda kv: sort_key(kv[0]))[-48:],
        "recent": recent,
        "crowdsec": {"error": cs["error"], "bans": bans},
        "geo": geoip.locate(reader, ip) if reader else None,
        "geo_ok": reader is not None,
        "geo_attr": geoip.attribution(reader),
    }


def geo_reader():
    """Ouvre la base à la demande, et la rouvre si le fichier a été remplacé (mise à jour)."""
    global _geo_reader, _geo_mtime
    try:
        mtime = os.path.getmtime(GEOIP_DB)
    except OSError:
        _geo_reader, _geo_mtime = None, None
        return None
    if _geo_reader is None or mtime != _geo_mtime:
        _geo_reader = geoip.open_db(GEOIP_DB)
        _geo_mtime = mtime
    return _geo_reader


def build_geo(limit, filters, country=""):
    """Agrégation par pays, ville et IP, avec scans et bans CrowdSec."""
    all_entries = read_access(limit)
    entries = apply_filters(all_entries, filters)
    reader = geo_reader()

    ips = Counter(e["ip"] for e in entries)
    errs = Counter(e["ip"] for e in entries if e["status"][0] in "45")
    scans = Counter(e["ip"] for e in entries if SUSPICIOUS_RE.search(e["path"]))
    cs = crowdsec_decisions()
    banned = {d.get("value") for d in cs["decisions"]}

    located = {ip: (geoip.locate(reader, ip) if reader else None) for ip in ips}
    if country:  # filtre pays (clic sur la carte ou dans le tableau)
        ips = Counter({ip: n for ip, n in ips.items() if (located[ip] or {}).get("cc") == country})
    unlocated = sum(1 for ip in ips if not located[ip])

    countries = {}  # cc -> agrégats
    cities = Counter()
    city_xy = {}  # (ville, cc, pays) -> (lat, lon)
    for ip, n in ips.items():
        loc = located[ip]
        cc = loc["cc"] if loc else "??"
        row = countries.setdefault(cc, {"cc": cc, "name": loc["country"] if loc else "Inconnu",
                                        "requests": 0, "ips": 0, "scans": 0, "bans": 0})
        row["requests"] += n
        row["ips"] += 1
        row["scans"] += scans.get(ip, 0)
        row["bans"] += 1 if ip in banned else 0
        if loc and loc["city"]:
            key = (loc["city"], cc, loc["country"])
            cities[key] += n
            if loc.get("lat") is not None and loc.get("lon") is not None:
                city_xy[key] = (loc["lat"], loc["lon"])
    points = [
        {"lat": city_xy[k][0], "lon": city_xy[k][1], "label": f"{k[0]}, {k[2]}", "requests": n, "cc": k[1]}
        for k, n in cities.most_common(200) if k in city_xy
    ]

    total = sum(ips.values()) or 1
    country_rows = sorted(countries.values(), key=lambda r: r["requests"], reverse=True)
    for r in country_rows:
        r["share"] = round(r["requests"] * 100 / total, 1)

    top_ips = [
        {"ip": ip, "cc": (located[ip] or {}).get("cc", "??"), "requests": n,
         "errors": errs.get(ip, 0), "scans": scans.get(ip, 0), "banned": ip in banned}
        for ip, n in ips.most_common(100)
    ]
    return {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "db_ok": reader is not None,
        "download": geoupdate.snapshot(),
        "geo_attr": geoip.attribution(reader),
        "db_path": GEOIP_DB,
        "db_exists": os.path.exists(GEOIP_DB),
        "db_dir": os.path.dirname(GEOIP_DB),
        "db_dir_files": (sorted(os.listdir(os.path.dirname(GEOIP_DB)))[:20]
                         if os.path.isdir(os.path.dirname(GEOIP_DB)) else None),
        "zones": Counter(e["zone"] for e in all_entries).most_common(),
        "ip_count": len(ips),
        "country": country,
        "unlocated": unlocated,
        "crowdsec_error": cs["error"],
        "countries": country_rows,
        "points": points,
        "cities": [{"city": c, "cc": cc, "country": cn, "requests": n}
                   for (c, cc, cn), n in cities.most_common(30)],
        "top_ips": top_ips,
    }


# Cache court : évite de reparser les logs à chaque rafraîchissement ou requête parallèle.
CACHE_TTL = int(os.environ.get("CACHE_TTL", "15"))
_cache = {}
_cache_lock = threading.Lock()


def cached(key, compute):
    now = time.monotonic()
    with _cache_lock:
        hit = _cache.get(key)
        if hit and now - hit[0] < CACHE_TTL:
            return hit[1]
    value = compute()
    with _cache_lock:
        _cache[key] = (time.monotonic(), value)
        if len(_cache) > 200:  # borne la mémoire
            _cache.clear()
    return value


class Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass  # pas de log par requête

    def _auth_ok(self):
        if not DASH_PASSWORD:
            return True
        hdr = self.headers.get("Authorization", "")
        if not hdr.startswith("Basic "):
            return False
        try:
            user, pwd = base64.b64decode(hdr[6:]).decode().split(":", 1)
        except (ValueError, UnicodeDecodeError):
            return False
        return hmac.compare_digest(user, DASH_USER) and hmac.compare_digest(pwd, DASH_PASSWORD)

    def _send(self, code, body, ctype, csp=False):
        try:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            if csp:  # pages HTML sans JavaScript : aucune ressource externe ni script
                self.send_header("Content-Security-Policy",
                                 "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'")
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass  # le client a fermé la connexion (rafraîchissement, timeout du proxy)

    def _filters_from(self, q):
        f = {}
        zone = q.get("zone", [""])[0][:100]
        if zone:
            f["zone"] = zone
        cls = q.get("cls", [""])[0]
        if CLS_RE.match(cls):
            f["cls"] = cls
        ip = q.get("ip", [""])[0][:64]
        if ip:
            f["ip"] = ip
        if q.get("lan", [""])[-1] != "show":  # par défaut : LAN masqué
            f["public"] = True
        try:
            hours = int(q.get("hours", ["1"])[0])  # défaut : 1 h, « all » = tout
        except ValueError:
            hours = 0
        if hours > 0:
            f["hours"] = min(hours, 24 * 90)
        return f

    def do_GET(self):
        if not self._auth_ok():
            self.send_response(401)
            self.send_header("WWW-Authenticate", 'Basic realm="nginx-sec-dashboard"')
            self.send_header("Content-Length", "0")
            self.end_headers()
            return

        url = urlparse(self.path)
        q = parse_qs(url.query)

        # Pages HTML rendues par le serveur (sans JavaScript)
        if url.path == "/":
            params = {k: q.get(k, [""])[0][:64] for k in ("zone", "cls", "ip", "hours", "ipf", "banf", "theme")}
            params["lan"] = "show" if q.get("lan", [""])[-1] == "show" else ""
            params["hours"] = q.get("hours", ["1"])[0][:64]
            filters = self._filters_from(q)
            key = ("ssr-summary", MAX_LINES, tuple(sorted(filters.items())))
            d = cached(key, lambda: build_summary(MAX_LINES, filters))
            page = ui.render_index(d, params).encode()
            return self._send(200, page, "text/html; charset=utf-8", csp=True)

        if url.path == "/geo/config":
            theme = q.get("theme", [""])[0][:16]
            raw = " ".join(q.get("c", []))[:200]  # plusieurs cases cochées : c=CN&c=RU
            codes, invalid = [], []
            for tok in re.split(r"[\s,;]+", raw.upper()):
                if not tok:
                    continue
                if re.fullmatch(r"[A-Z]{2}", tok):
                    if tok not in codes:
                        codes.append(tok)
                else:
                    invalid.append(tok[:10])
            codes = codes[:50]
            page = ui.render_geo_config(codes, invalid[:10], theme).encode()
            return self._send(200, page, "text/html; charset=utf-8", csp=True)

        if url.path == "/geo":
            params = {k: q.get(k, [""])[0][:64] for k in ("zone", "cls", "hours", "theme", "country")}
            params["lan"] = "show" if q.get("lan", [""])[-1] == "show" else ""
            params["hours"] = q.get("hours", ["1"])[0][:64]
            country = params["country"].upper() if re.fullmatch(r"[A-Za-z]{2}", params["country"]) else ""
            params["country"] = country
            filters = self._filters_from(q)
            key = ("ssr-geo", MAX_LINES, tuple(sorted(filters.items())), country)
            d = cached(key, lambda: build_geo(MAX_LINES, filters, country))
            return self._send(200, ui.render_geo(d, params).encode(), "text/html; charset=utf-8", csp=True)

        if url.path == "/ip":
            ip = q.get("ip", [""])[0][:64].strip()
            theme = q.get("theme", [""])[0][:16]
            if not ip:
                return self._send(200, ui.render_detail(None, "", theme).encode(), "text/html; charset=utf-8", csp=True)
            d = cached(("ssr-detail", MAX_LINES, ip), lambda: build_detail(ip, MAX_LINES))
            return self._send(200, ui.render_detail(d, ip, theme).encode(), "text/html; charset=utf-8", csp=True)

        if url.path == "/api/summary":
            try:
                limit = int(q.get("limit", [str(MAX_LINES)])[0])
            except ValueError:
                limit = MAX_LINES
            limit = max(100, min(limit, 200000))
            filters = self._filters_from(q)
            key = ("summary", limit, tuple(sorted(filters.items())))
            body = cached(key, lambda: json.dumps(build_summary(limit, filters), default=str).encode())
            return self._send(200, body, "application/json")

        if url.path == "/api/detail":
            ip = q.get("ip", [""])[0][:64].strip()
            if not ip:
                return self._send(400, b'{"error":"ip manquante"}', "application/json")
            try:
                limit = int(q.get("limit", [str(MAX_LINES)])[0])
            except ValueError:
                limit = MAX_LINES
            limit = max(100, min(limit, 200000))
            key = ("detail", limit, ip)
            body = cached(key, lambda: json.dumps(build_detail(ip, limit), default=str).encode())
            return self._send(200, body, "application/json")

        if url.path == "/api/health":
            return self._send(200, b'{"ok":true}', "application/json")

        return super().do_GET()


def main():
    geoupdate.start_background(GEOIP_DB, enabled=GEOIP_AUTO)
    handler = functools.partial(Handler, directory=STATIC)
    server = http.server.ThreadingHTTPServer((HOST, PORT), handler)
    print(f"nginx-sec-dashboard sur {HOST}:{PORT}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
