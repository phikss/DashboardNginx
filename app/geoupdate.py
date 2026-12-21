"""Téléchargement automatique de la base DB-IP Lite (City, MMDB) au démarrage.

Sans compte ni clé. Le fichier est téléchargé dans un fichier temporaire, validé
en l'ouvrant comme base MMDB, puis remplacé atomiquement. Une base existante
n'est jamais remplacée par un fichier invalide. Mise à jour toutes les 24 h si
le fichier a plus de MAX_AGE_DAYS jours.
"""
import datetime as dt
import gzip
import os
import threading
import time
import urllib.error
import urllib.request

import geoip

URL_TEMPLATE = os.environ.get(
    "GEOIP_URL_TEMPLATE", "https://download.db-ip.com/free/dbip-city-lite-{y}-{m:02d}.mmdb.gz"
)
MAX_AGE_DAYS = 31
MAX_BYTES = 1024 * 1024 * 1024  # garde-fou : 1 Go décompressé au maximum
CHECK_EVERY = 24 * 3600

status = {"state": "idle", "message": "", "updated": None}
_lock = threading.Lock()


def _set(state, message="", updated=None):
    with _lock:
        status["state"] = state
        status["message"] = message
        if updated:
            status["updated"] = updated


def snapshot():
    with _lock:
        return dict(status)


def candidate_urls(today=None):
    """Mois courant, puis mois précédent (le fichier du mois n'est pas toujours publié tout de suite)."""
    today = today or dt.date.today()
    first = today.replace(day=1)
    prev = (first - dt.timedelta(days=1)).replace(day=1)
    return [URL_TEMPLATE.format(y=d.year, m=d.month) for d in (first, prev)]


def needs_update(path):
    if not os.path.exists(path):
        return True
    age = time.time() - os.path.getmtime(path)
    return age > MAX_AGE_DAYS * 86400


def _fetch(url, dest_dir):
    """Télécharge et décompresse vers un fichier temporaire. Renvoie son chemin."""
    tmp = os.path.join(dest_dir, ".dbip-download.partial")
    req = urllib.request.Request(url, headers={"User-Agent": "nginx-sec-dashboard"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        with gzip.GzipFile(fileobj=resp) as gz, open(tmp, "wb") as out:
            written = 0
            while True:
                chunk = gz.read(1024 * 1024)
                if not chunk:
                    break
                written += len(chunk)
                if written > MAX_BYTES:
                    raise ValueError("fichier trop volumineux")
                out.write(chunk)
    return tmp


def update(dest):
    """Télécharge la base vers `dest` si nécessaire. Renvoie True si la base a changé."""
    dest_dir = os.path.dirname(dest) or "."
    os.makedirs(dest_dir, exist_ok=True)
    _set("downloading", "Téléchargement de la base DB-IP Lite en cours")
    last_error = "aucune URL essayée"
    for url in candidate_urls():
        try:
            tmp = _fetch(url, dest_dir)
        except urllib.error.HTTPError as e:
            last_error = f"HTTP {e.code} sur {url}"
            if e.code == 404:  # mois pas encore publié : on tente le précédent
                continue
            break
        except (urllib.error.URLError, OSError, ValueError, EOFError) as e:
            last_error = f"{type(e).__name__} : {e}"
            break
        # Validation : une base illisible n'écrase jamais l'existante
        reader = geoip.open_db(tmp)
        if reader is None:
            os.remove(tmp)
            _set("error", f"Fichier téléchargé invalide ({url}), base précédente conservée")
            return False
        if not reader.database_type or "dbip" not in reader.database_type.lower():
            os.remove(tmp)
            _set("error", "Fichier inattendu (type de base inconnu), base précédente conservée")
            return False
        os.replace(tmp, dest)
        _set("ok", f"Base DB-IP Lite installée depuis {url}",
             updated=dt.datetime.now().isoformat(timespec="seconds"))
        return True
    _set("error", f"Téléchargement impossible : {last_error}")
    return False


def start_background(dest, enabled=True):
    """Thread de fond : télécharge au démarrage si absent ou ancien, puis une fois par jour."""
    if not enabled:
        _set("disabled", "Téléchargement automatique désactivé (GEOIP_AUTO=0)")
        return None

    def loop():
        while True:
            try:
                if needs_update(dest):
                    update(dest)
                elif status["state"] in ("idle", "disabled"):
                    _set("ok", "Base présente", updated=None)
            except Exception as e:  # le thread ne doit jamais mourir
                _set("error", f"Erreur inattendue : {type(e).__name__}")
            time.sleep(CHECK_EVERY)

    t = threading.Thread(target=loop, name="geoip-update", daemon=True)
    t.start()
    return t
