"""Peticiones HTTP con caché en disco, límite de ritmo y reintentos (solo stdlib)."""
from __future__ import annotations

import hashlib
import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

USER_AGENT = "GhostPlaylist/1.0 (+local app)"


class NetError(Exception):
    """Fallo de red o respuesta de error de la API."""


class Fetcher:
    def __init__(self, cache_dir: str | None, min_interval: float = 0.11,
                 ttl: float = 7 * 86400, timeout: float = 15.0):
        self.cache_dir = cache_dir
        self.min_interval = min_interval
        self.ttl = ttl
        self.timeout = timeout
        self._lock = threading.Lock()
        self._last = 0.0
        self.requests = 0
        self.cache_hits = 0
        if cache_dir:
            os.makedirs(cache_dir, exist_ok=True)

    # ---- caché ----
    def _cache_path(self, url: str) -> str | None:
        if not self.cache_dir:
            return None
        h = hashlib.sha256(url.encode("utf-8")).hexdigest()
        return os.path.join(self.cache_dir, h[:2], h + ".json")

    def _cache_get(self, url: str, ttl: float):
        p = self._cache_path(url)
        if not p or not os.path.exists(p):
            return None
        if ttl >= 0 and time.time() - os.path.getmtime(p) > ttl:
            return None
        try:
            with open(p, "r", encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return None

    def _cache_put(self, url: str, data) -> None:
        p = self._cache_path(url)
        if not p:
            return
        os.makedirs(os.path.dirname(p), exist_ok=True)
        tmp = p + ".tmp%d" % threading.get_ident()
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        os.replace(tmp, p)

    # ---- red ----
    def _throttle(self) -> None:
        with self._lock:
            wait = self._last + self.min_interval - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            self._last = time.monotonic()

    def get_json(self, url: str, params: dict | None = None, ttl: float | None = None,
                 retries: int = 3):
        if params:
            url = url + ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
        ttl = self.ttl if ttl is None else ttl
        cached = self._cache_get(url, ttl)
        if cached is not None:
            self.cache_hits += 1
            return cached
        last_err: Exception | None = None
        for attempt in range(retries + 1):
            self._throttle()
            self.requests += 1
            try:
                req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT,
                                                           "Accept": "application/json"})
                with urllib.request.urlopen(req, timeout=self.timeout) as r:
                    data = json.loads(r.read().decode("utf-8"))
            except urllib.error.HTTPError as e:
                last_err = e
                if e.code in (429, 500, 502, 503, 504) and attempt < retries:
                    time.sleep(1.5 * (attempt + 1))
                    continue
                raise NetError("HTTP %s en %s" % (e.code, _short(url))) from e
            except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
                last_err = e
                if attempt < retries:
                    time.sleep(1.0 * (attempt + 1))
                    continue
                raise NetError("Sin conexión con %s (%s)" % (_short(url), e)) from e
            # Deezer devuelve errores dentro del JSON con HTTP 200
            if isinstance(data, dict) and isinstance(data.get("error"), dict):
                code = data["error"].get("code")
                if code == 4 and attempt < retries:  # Quota limit exceeded
                    time.sleep(5.0)
                    continue
                if code == 800:  # no data
                    data = {"data": []}
                else:
                    raise NetError("API: %s" % data["error"].get("message", data["error"]))
            self._cache_put(url, data)
            return data
        raise NetError(str(last_err))


def get_text(fetcher: "Fetcher", url: str, ttl: float = 30 * 86400) -> str:
    """Descarga una página como texto (con caché). Para vistas previas de enlaces."""
    cached = fetcher._cache_get("TEXT " + url, ttl)
    if cached is not None:
        return cached.get("text", "")
    fetcher._throttle()
    fetcher.requests += 1
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 " + USER_AGENT,
                                                   "Accept-Language": "es-ES,es;q=0.9,en;q=0.8"})
        with urllib.request.urlopen(req, timeout=fetcher.timeout) as r:
            text = r.read(600_000).decode("utf-8", "replace")
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise NetError("No se pudo abrir %s (%s)" % (_short(url), e)) from e
    fetcher._cache_put("TEXT " + url, {"text": text})
    return text


def _short(url: str) -> str:
    p = urllib.parse.urlsplit(url)
    return p.netloc + p.path
