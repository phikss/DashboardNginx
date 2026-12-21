"""Lecteur minimal de bases MaxMind (.mmdb, ex. GeoLite2-City), en Python pur.

Lecture seule via mmap. Aucune donnée n'est envoyée à l'extérieur : la base est
un fichier local monté dans le conteneur. Format décrit par MaxMind (MMDB v2).
"""
import ipaddress
import mmap
import struct

MARKER = b"\xab\xcd\xefMaxMind.com"


class Reader:
    def __init__(self, path):
        self._f = open(path, "rb")
        try:
            self._m = mmap.mmap(self._f.fileno(), 0, access=mmap.ACCESS_READ)
        except (ValueError, OSError):
            self._f.close()
            raise
        m = self._m
        i = m.rfind(MARKER)
        if i < 0:
            raise ValueError("pas une base MaxMind DB")
        meta_start = i + len(MARKER)
        meta, _ = self._decode(meta_start, meta_start)
        self.node_count = meta["node_count"]
        self.record_size = meta["record_size"]
        self.ip_version = meta["ip_version"]
        self.database_type = str(meta.get("database_type", ""))
        if self.record_size not in (24, 28, 32):
            raise ValueError("record_size non géré")
        self.tree_size = self.node_count * (self.record_size * 2 // 8)
        self.data_base = self.tree_size + 16  # 16 octets nuls entre l'arbre et les données
        self._cache = {}

    def _node(self, node, bit):
        rs = self.record_size
        m = self._m
        off = node * (rs * 2 // 8)
        if rs == 24:
            b = m[off:off + 6]
            return int.from_bytes(b[3:6] if bit else b[0:3], "big")
        if rs == 28:
            b = m[off:off + 7]
            if bit:
                return ((b[3] & 0x0F) << 24) | int.from_bytes(b[4:7], "big")
            return ((b[3] & 0xF0) << 20) | int.from_bytes(b[0:3], "big")
        b = m[off:off + 8]  # rs == 32
        return int.from_bytes(b[4:8] if bit else b[0:4], "big")

    def _decode(self, o, base):
        """Décode la valeur à l'offset o. Les pointeurs sont relatifs à `base`."""
        m = self._m
        ctrl = m[o]
        o += 1
        t = ctrl >> 5
        if t == 1:  # pointeur
            ss = (ctrl >> 3) & 3
            vvv = ctrl & 7
            if ss == 0:
                p = (vvv << 8) | m[o]
                o += 1
            elif ss == 1:
                p = ((vvv << 16) | int.from_bytes(m[o:o + 2], "big")) + 2048
                o += 2
            elif ss == 2:
                p = ((vvv << 24) | int.from_bytes(m[o:o + 3], "big")) + 526336
                o += 3
            else:
                p = int.from_bytes(m[o:o + 4], "big")
                o += 4
            val, _ = self._decode(base + p, base)
            return val, o
        if t == 0:  # type étendu : l'octet suivant donne 7 + type
            t = 7 + m[o]
            o += 1
        size = ctrl & 0x1F
        if size == 29:
            size = 29 + m[o]
            o += 1
        elif size == 30:
            size = 285 + int.from_bytes(m[o:o + 2], "big")
            o += 2
        elif size == 31:
            size = 65821 + int.from_bytes(m[o:o + 3], "big")
            o += 3
        if t == 7:  # map
            out = {}
            for _ in range(size):
                k, o = self._decode(o, base)
                v, o = self._decode(o, base)
                out[k] = v
            return out, o
        if t == 11:  # tableau
            arr = []
            for _ in range(size):
                v, o = self._decode(o, base)
                arr.append(v)
            return arr, o
        if t == 14:  # booléen : la taille porte la valeur
            return bool(size), o
        raw = m[o:o + size]
        o += size
        if t == 2:
            return raw.decode("utf-8", "replace"), o
        if t == 3:
            return struct.unpack(">d", raw)[0], o
        if t == 15:
            return struct.unpack(">f", raw)[0], o
        if t == 4:
            return bytes(raw), o
        if t in (5, 6, 9, 10):
            return (int.from_bytes(raw, "big") if raw else 0), o
        if t == 8:  # int32
            v = int.from_bytes(raw, "big") if raw else 0
            if size == 4 and v >= 2 ** 31:
                v -= 2 ** 32
            return v, o
        raise ValueError(f"type MMDB inconnu : {t}")

    def lookup(self, ip):
        """Renvoie l'enregistrement brut (dict) pour une IP, ou None."""
        if ip in self._cache:
            return self._cache[ip]
        try:
            addr = ipaddress.ip_address(ip)
        except ValueError:
            return None
        if self.ip_version == 4:
            if addr.version != 4:
                return None
            nbits = 32
        else:
            nbits = 128  # une IPv4 se cherche sous ::/96 dans une base IPv6
        bits = int(addr)
        node = 0
        for i in range(nbits - 1, -1, -1):
            node = self._node(node, (bits >> i) & 1)
            if node >= self.node_count:
                break
        rec = None
        if node > self.node_count:
            rec, _ = self._decode(self.data_base + (node - self.node_count - 16), self.data_base)
        if len(self._cache) > 50000:  # borne la mémoire
            self._cache.clear()
        self._cache[ip] = rec
        return rec


def attribution(reader):
    """Mention de licence à afficher, selon la base (type MMDB) : MaxMind ou DB-IP."""
    name = (reader.database_type if reader else "").lower()
    if "dbip" in name or "db-ip" in name:
        return "IP geolocation by DB-IP (db-ip.com), licence CC BY 4.0."
    if "geolite" in name or "geoip" in name:
        return "This product includes GeoLite2 data created by MaxMind, available from https://www.maxmind.com"
    return ""


def open_db(path):
    """Ouvre la base, ou renvoie None si elle est absente ou invalide."""
    try:
        return Reader(path)
    except (OSError, ValueError, IndexError, KeyError):
        return None


def locate(reader, ip):
    """Pays et ville d'une IP, ou None si inconnue."""
    rec = reader.lookup(ip)
    if not rec:
        return None
    country = rec.get("country") or rec.get("registered_country") or {}
    city = rec.get("city") or {}
    loc = rec.get("location") or {}
    return {
        "lat": loc.get("latitude"),
        "lon": loc.get("longitude"),
        "cc": country.get("iso_code", "") or "??",
        "country": (country.get("names") or {}).get("fr")
        or (country.get("names") or {}).get("en")
        or country.get("iso_code", "") or "Inconnu",
        "city": (city.get("names") or {}).get("en", ""),
    }
