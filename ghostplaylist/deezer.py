"""Cliente de la API pública de Deezer (gratis, sin clave).

Endpoints usados: /search/track, /track/{id}, /artist/{id}/top,
/artist/{id}/related, /artist/{id}/radio. Límite oficial: 50 peticiones / 5 s.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field, asdict

from .net import Fetcher, NetError

API = "https://api.deezer.com"


@dataclass
class Track:
    id: int
    title: str
    artist: str
    artist_id: int
    album: str = ""
    album_id: int = 0
    duration: int = 0          # segundos
    rank: int = 0              # popularidad Deezer (0..1.000.000)
    explicit: bool = False
    preview: str = ""          # mp3 de 30 s
    link: str = ""
    cover: str = ""
    bpm: float = 0.0           # 0 = desconocido
    release: str = ""          # AAAA-MM-DD
    genres: list = field(default_factory=list)   # géneros del álbum (Deezer)
    tags: list = field(default_factory=list)     # etiquetas Last.fm (opcional)
    extra: dict = field(default_factory=dict)

    @property
    def year(self) -> int:
        m = re.match(r"(\d{4})", self.release or "")
        return int(m.group(1)) if m else 0

    def label(self) -> str:
        return "%s - %s" % (self.artist, self.title)

    def to_dict(self) -> dict:
        d = asdict(self)
        d.pop("extra", None)
        return d


def track_from_json(d: dict) -> Track | None:
    if not isinstance(d, dict) or not d.get("id") or d.get("type", "track") != "track":
        return None
    if d.get("readable") is False:
        return None
    art = d.get("artist") or {}
    alb = d.get("album") or {}
    return Track(
        id=int(d["id"]),
        title=d.get("title") or d.get("title_short") or "",
        artist=art.get("name", ""),
        artist_id=int(art.get("id") or 0),
        album=alb.get("title", ""),
        album_id=int(alb.get("id") or 0),
        duration=int(d.get("duration") or 0),
        rank=int(d.get("rank") or 0),
        explicit=bool(d.get("explicit_lyrics")),
        preview=d.get("preview") or "",
        link=d.get("link") or ("https://www.deezer.com/track/%s" % d["id"]),
        cover=alb.get("cover_medium") or alb.get("cover") or "",
        bpm=float(d.get("bpm") or 0.0),
        release=d.get("release_date") or "",
    )


_SEP = re.compile(r"\s+[-–—]\s+|\s+by\s+|\s*\|\s*")
_DZ_TRACK = re.compile(r"deezer\.com/(?:[a-z]{2}/)?track/(\d+)")
_DZ_SHORT = re.compile(r"(?:dzr\.page\.link|link\.deezer\.com)/")


def split_query(q: str) -> tuple[str, str] | None:
    """'Artista - Título' -> (artista, título)."""
    parts = _SEP.split(q.strip(), maxsplit=1)
    if len(parts) == 2 and parts[0].strip() and parts[1].strip():
        return parts[0].strip(), parts[1].strip()
    return None


class Deezer:
    def __init__(self, fetcher: Fetcher):
        self.f = fetcher

    def _list(self, path: str, params: dict | None = None, ttl: float | None = None) -> list[Track]:
        data = self.f.get_json(API + path, params, ttl=ttl)
        out = []
        for d in (data.get("data") or []):
            t = track_from_json(d)
            if t:
                out.append(t)
        return out

    def search(self, q: str, limit: int = 10) -> list[Track]:
        q = q.strip()
        if not q:
            return []
        return self._list("/search/track", {"q": q, "limit": limit})

    def get_track(self, track_id: int) -> Track | None:
        d = self.f.get_json(API + "/track/%d" % int(track_id), ttl=30 * 86400)
        return track_from_json(d)

    def details(self, t: Track) -> Track:
        """Completa bpm, fecha de salida (/track/{id}) y géneros del álbum (/album/{id})."""
        try:
            full = self.get_track(t.id)
        except NetError:
            full = None
        if full:
            t.bpm = full.bpm or t.bpm
            t.release = full.release or t.release
            t.album_id = t.album_id or full.album_id
            if not t.cover:
                t.cover = full.cover
        if t.album_id and not t.genres:
            t.genres = self.album_genres(t.album_id)
        return t

    def album_genres(self, album_id: int) -> list[str]:
        try:
            d = self.f.get_json(API + "/album/%d" % int(album_id), ttl=60 * 86400)
        except NetError:
            return []
        g = (d.get("genres") or {}).get("data") or []
        return [x.get("name", "") for x in g if isinstance(x, dict) and x.get("name")]

    def artist_top(self, artist_id: int, limit: int = 10) -> list[Track]:
        return self._list("/artist/%d/top" % artist_id, {"limit": limit})

    def artist_radio(self, artist_id: int, limit: int = 40) -> list[Track]:
        # La radio cambia en cada llamada: caché más corta
        return self._list("/artist/%d/radio" % artist_id, {"limit": limit}, ttl=86400)

    def artist_related(self, artist_id: int, limit: int = 20) -> list[dict]:
        data = self.f.get_json(API + "/artist/%d/related" % artist_id, {"limit": limit})
        return [a for a in (data.get("data") or []) if isinstance(a, dict) and a.get("id")]

    def resolve(self, query: str) -> Track | None:
        """Convierte lo que escribe el usuario (texto, enlace Deezer) en una canción."""
        q = (query or "").strip()
        if not q:
            return None
        m = _DZ_TRACK.search(q)
        if m:
            return self.get_track(int(m.group(1)))
        if _DZ_SHORT.search(q):
            return None
        sp = split_query(q)
        if sp:
            artist, title = sp
            res = self._list("/search/track", {"q": 'artist:"%s" track:"%s"' % (artist, title), "limit": 10})
            best = _best_match(res, artist, title)
            if best:
                return best
            # A veces la gente escribe Título - Artista
            res = self._list("/search/track", {"q": 'artist:"%s" track:"%s"' % (title, artist), "limit": 10})
            best = _best_match(res, title, artist)
            if best:
                return best
        res = self.search(q, limit=10)
        return res[0] if res else None


def norm(s: str) -> str:
    import unicodedata
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def _best_match(res: list[Track], artist: str, title: str) -> Track | None:
    if not res:
        return None
    na, nt = norm(artist), norm(title)

    def score(t: Track) -> float:
        s = 0.0
        ta, tt = norm(t.artist), norm(t.title)
        if ta == na:
            s += 3
        elif na in ta or ta in na:
            s += 1.5
        if tt == nt:
            s += 3
        elif tt.startswith(nt) or nt in tt:
            s += 1.5
        # Preferir versiones originales
        if re.search(r"\b(live|en directo|en vivo|karaoke|remix|acoustic|acustic)", t.title, re.I) and \
                not re.search(r"\b(live|directo|vivo|remix|acoustic|acustic)", title, re.I):
            s -= 1.5
        s += min(t.rank, 1_000_000) / 1_000_000
        return s

    best = max(res, key=score)
    return best if score(best) >= 2.5 else None
