"""Last.fm (opcional, clave gratuita): canciones similares a una canción.

Es la fuente más parecida al "recomendado" de Spotify: similitud basada en
lo que escucha la gente (filtrado colaborativo). Sin clave, la app funciona
solo con Deezer.
"""
from __future__ import annotations

from .net import Fetcher, NetError

API = "https://ws.audioscrobbler.com/2.0/"


class LastFM:
    def __init__(self, fetcher: Fetcher, api_key: str):
        self.f = fetcher
        self.key = (api_key or "").strip()

    @property
    def enabled(self) -> bool:
        return bool(self.key)

    def _call(self, method: str, **params) -> dict:
        params.update({"method": method, "api_key": self.key, "format": "json", "autocorrect": 1})
        data = self.f.get_json(API, params)
        if isinstance(data, dict) and "error" in data and not isinstance(data["error"], dict):
            if data.get("error") in (6,):  # no encontrado
                return {}
            raise NetError("Last.fm: %s" % data.get("message", data["error"]))
        return data

    def similar_tracks(self, artist: str, title: str, limit: int = 40) -> list[tuple[str, str, float]]:
        """[(artista, título, match 0..1)]"""
        if not self.enabled:
            return []
        data = self._call("track.getsimilar", artist=artist, track=title, limit=limit)
        out = []
        for t in ((data.get("similartracks") or {}).get("track") or []):
            try:
                out.append(((t.get("artist") or {}).get("name", ""), t.get("name", ""),
                            float(t.get("match") or 0)))
            except (TypeError, ValueError):
                continue
        return [x for x in out if x[0] and x[1]]

    def similar_artists(self, artist: str, limit: int = 20) -> list[tuple[str, float]]:
        if not self.enabled:
            return []
        data = self._call("artist.getsimilar", artist=artist, limit=limit)
        out = []
        for a in ((data.get("similarartists") or {}).get("artist") or []):
            try:
                out.append((a.get("name", ""), float(a.get("match") or 0)))
            except (TypeError, ValueError):
                continue
        return [x for x in out if x[0]]

    def track_tags(self, artist: str, title: str, limit: int = 12) -> list[str]:
        """Etiquetas que la gente pone a la canción (balada, dance, christmas...)."""
        if not self.enabled:
            return []
        data = self._call("track.gettoptags", artist=artist, track=title)
        tags = ((data.get("toptags") or {}).get("tag") or [])
        out = []
        for t in tags[:limit]:
            try:
                if int(t.get("count") or 0) >= 5:
                    out.append(str(t.get("name", "")).lower())
            except (TypeError, ValueError):
                continue
        return out

    def check(self) -> bool:
        """True si la clave funciona."""
        try:
            data = self._call("artist.getinfo", artist="Queen")
        except NetError:
            return False
        return "artist" in data
