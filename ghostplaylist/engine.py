"""Motor: de 1-5 canciones semilla a una playlist completa para un uso concreto.

Idea (parecida a "Recomendadas" de Spotify):
  1. Se buscan las semillas en Deezer.
  2. Se juntan candidatas de varias fuentes: radio del artista (mezcla de
     artistas parecidos que hace Deezer), éxitos de artistas relacionados,
     otras del mismo artista y, si hay clave, canciones similares de Last.fm.
  3. Cada candidata suma puntos por cada fuente y, sobre todo, por cuántas
     semillas distintas la "votan" (consenso).
  4. Se ajusta al uso: tempo (BPM), popularidad, época, letras explícitas.
  5. Se eligen con variedad (máx. N por artista) y se ordenan según el
     "flujo" del perfil (plana, ola, subida, bajada) sin repetir artista seguido.
"""
from __future__ import annotations

import math
import random
import re
import statistics
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Callable

from .contexts import Brief, Profile, interpret
from .deezer import Deezer, Track, norm, split_query, _best_match
from .lastfm import LastFM
from .links import spotify_to_query, SPOTIFY_TRACK
from .net import NetError

JUNK = re.compile(
    r"\b(karaoke|instrumental version|originally performed|made famous|in the style of|"
    r"tribute|cover version|8[- ]?bit|lullaby|nana para bebes|ringtone|sped up|slowed|"
    r"nightcore|reverb|tiktok version|medley|interlude|intro|outro|skit)\b", re.I)
LIVE = re.compile(r"\b(live|en directo|en vivo|ao vivo|concert|unplugged)\b", re.I)
SEASONAL = re.compile(
    r"(christmas|xmas|navidad|navideñ|villancico|jingle bell|santa claus|let it snow|winter wonderland|"
    r"\bnoel\b|mistletoe|sleigh|rudolph|cold outside|silent night|noche de paz|holly jolly|"
    r"campana sobre campana|peces en el r[ií]o|the more you give|happy xmas|feliz a[ñn]o nuevo)", re.I)
CALM_TAGS = {"ballad", "ballads", "slow", "mellow", "chill", "chillout", "sad", "acoustic", "soft",
             "relaxing", "piano", "calm", "sleep", "melancholic", "melancholy", "balada", "slow jam"}
ENERGY_TAGS = {"dance", "party", "energetic", "upbeat", "workout", "club", "edm", "house", "reggaeton",
               "perreo", "dancehall", "electro", "techno", "gym", "running", "fast", "hype", "banger"}
HARD_TAGS = {"metal", "heavy metal", "death metal", "black metal", "thrash metal", "hardcore",
             "screamo", "grindcore", "drill", "horrorcore", "metalcore"}
VARIANT = re.compile(r"\s*[\(\[][^\)\]]*[\)\]]|\s+-\s+.*$")


@dataclass
class Request:
    seeds: list[str]
    count: int | None = None
    minutes: int | None = None
    brief: str = ""
    profile: str = "auto"
    client: str = ""
    title: str = ""
    include_seeds: bool = True
    explicit: bool | None = None
    max_per_artist: int | None = None
    popularity: float | None = None
    flow: str | None = None
    exclude_artists: list[str] = field(default_factory=list)
    random_seed: int | None = None

    @classmethod
    def from_dict(cls, d: dict) -> "Request":
        known = {k: d[k] for k in cls.__dataclass_fields__ if k in d}
        r = cls(**known)
        r.seeds = [s for s in (r.seeds or []) if isinstance(s, str) and s.strip()][:10]
        r.exclude_artists = [s for s in (r.exclude_artists or []) if isinstance(s, str)]
        for k in ("count", "minutes", "max_per_artist", "random_seed"):
            v = getattr(r, k)
            if v in ("", None):
                setattr(r, k, None)
            else:
                setattr(r, k, int(v))
        if r.popularity not in (None, ""):
            r.popularity = max(0.0, min(1.0, float(r.popularity)))
        else:
            r.popularity = None
        return r


@dataclass(eq=False)
class Cand:
    track: Track
    weights: list[float] = field(default_factory=list)
    reasons: list[tuple[float, str]] = field(default_factory=list)
    seeds: set = field(default_factory=set)
    score: float = 0.0
    energy: float | None = None
    is_seed: bool = False

    def add(self, w: float, reason: str, seed_idx: int) -> None:
        self.weights.append(w)
        self.reasons.append((w, reason))
        self.seeds.add(seed_idx)

    def reason(self) -> str:
        if self.is_seed:
            return "Semilla"
        if not self.reasons:
            return ""
        best = max(self.reasons, key=lambda x: x[0])[1]
        if len(self.seeds) > 1:
            best += " · encaja con %d semillas" % len(self.seeds)
        return best


def song_key(t: Track) -> str:
    title = VARIANT.sub("", t.title) or t.title
    artist = re.split(r",|&| feat\.? | ft\.? | x | y ", t.artist, flags=re.I)[0]
    return norm(artist) + "|" + norm(title)


class Engine:
    def __init__(self, deezer: Deezer, lastfm: LastFM | None = None,
                 log: Callable[[str], None] | None = None):
        self.dz = deezer
        self.lf = lastfm if lastfm and lastfm.enabled else None
        self._log = log or (lambda m: None)

    def log(self, msg: str) -> None:
        self._log(msg)

    # ------------------------------------------------------------------ API
    def generate(self, req: Request) -> dict:
        t0 = time.time()
        brief: Brief = interpret(req.brief or "", req.profile)
        p: Profile = brief.profile
        if req.explicit is not None:
            p.explicit_ok = bool(req.explicit)
        if req.max_per_artist:
            p.max_per_artist = max(1, req.max_per_artist)
        if req.popularity is not None:
            p.popularity = req.popularity
        if req.flow in ("plana", "subida", "bajada", "ola"):
            p.flow = req.flow
        minutes = req.minutes or (None if req.count else brief.minutes)
        count = req.count or (None if minutes else brief.count) or (None if minutes else 30)
        if count:
            count = max(5, min(200, count))
        if minutes:
            minutes = max(10, min(600, minutes))
        rnd = random.Random(req.random_seed if req.random_seed is not None else int(t0))
        warnings: list[str] = []
        self.log("Encargo entendido: " + ", ".join(p.notes))

        # 1. Semillas
        seeds = self._resolve_seeds(req.seeds, warnings)
        if not seeds:
            raise ValueError("No he encontrado ninguna de las canciones semilla. Prueba con 'Artista - Canción'.")
        self.log("Semillas: " + " | ".join(s.label() for s in seeds))
        self._details(seeds)
        seed_keys = {song_key(s) for s in seeds}
        seed_bpms = [self._eff_bpm(s.bpm, p) for s in seeds if s.bpm > 0]

        # 2. Candidatas
        cands: dict[str, Cand] = {}
        artist_votes: dict[int, set] = {}
        self._gather(seeds, cands, artist_votes, warnings)
        need = count or max(10, int(minutes * 60 / 210) + 2)
        excluded = {norm(a) for a in req.exclude_artists if a.strip()}

        def eligible() -> list[Cand]:
            out = []
            for key, c in cands.items():
                t = c.track
                if key in seed_keys:
                    continue
                if norm(t.artist) in excluded:
                    continue
                if t.explicit and not p.explicit_ok:
                    continue
                if t.duration and not (p.min_duration <= t.duration <= p.max_duration):
                    continue
                if JUNK.search(t.title) or JUNK.search(t.album or ""):
                    continue
                if LIVE.search(t.title):
                    continue
                if not p.seasonal and (SEASONAL.search(t.title) or SEASONAL.search(t.album or "")):
                    continue
                out.append(c)
            return out

        pool = eligible()
        n_art = len({c.track.artist_id for c in pool})
        if len(pool) < need * 2 or n_art * p.max_per_artist < need * 1.5:
            self.log("Pocas candidatas (%d); amplío con artistas de segundo nivel..." % len(pool))
            self._expand(cands, artist_votes, seeds)
            pool = eligible()
        self.log("Candidatas válidas: %d" % len(pool))
        if not pool:
            raise ValueError("No hay candidatas que cumplan los filtros. Prueba a permitir explícitas o cambiar semillas.")

        # 3. Puntuación base
        for c in pool:
            c.score = self._base_score(c, p, artist_votes) + rnd.uniform(-0.15, 0.15)
        pool.sort(key=lambda c: c.score, reverse=True)

        # 4. Detalles (BPM / año) solo de las mejores, y ajuste al uso
        short = pool[: max(need * 3, 60)]
        rest = [c for c in pool[len(short):] if c.track.bpm <= 0]  # reserva sin analizar
        self.log("Analizando tempo y año de %d canciones..." % len(short))
        self._details([c.track for c in short])
        self._tags([c.track for c in short])
        anchor = statistics.median(seed_bpms) if seed_bpms else None
        seed_genres = {g for s in seeds for g in s.genres}
        kept = []
        for c in short:
            fit = self._fit_score(c, p, anchor, seed_genres)
            if fit is None:
                continue  # fuera de tempo o de temporada según los datos
            c.score += fit
            kept.append(c)
        short = sorted(kept, key=lambda c: c.score, reverse=True)

        # 5. Selección con variedad
        chosen_seeds = [Cand(s, is_seed=True, score=99) for s in seeds] if req.include_seeds else []
        for c in chosen_seeds:
            c.energy = self._eff_bpm(c.track.bpm, p) or None
        picked = self._select(short + rest, chosen_seeds, p, count, minutes, seeds)
        if getattr(self, "_relaxed", 0):
            warnings.append("Faltaban artistas distintos: he permitido hasta %d canciones por artista." % (p.max_per_artist + self._relaxed))
        if (count and len(picked) < count) or (minutes and _dur(picked) < minutes * 60 * 0.95):
            warnings.append("Con estas semillas y filtros solo salen %d canciones adecuadas." % len(picked))

        known = sum(1 for c in picked if c.track.bpm > 0)
        if p.bpm and picked and known < len(picked) * 0.5:
            msg = "Deezer no tiene el tempo de %d de %d canciones: el ajuste de ritmo es aproximado." % (
                len(picked) - known, len(picked))
            if not self.lf:
                msg += " Con la clave gratis de Last.fm (AJUSTES) la app usa etiquetas como 'balada' o 'dance' para compensar."
            warnings.append(msg)

        # 6. Orden
        ordered = self._order(picked, p, rnd)
        used = {id(c) for c in ordered}
        alternates = [c for c in short + rest if id(c) not in used][:30]

        res = {
            "version": 1,
            "title": req.title or _auto_title(req, p),
            "client": req.client,
            "brief": req.brief,
            "profile": p.to_dict(),
            "created": time.strftime("%Y-%m-%d %H:%M"),
            "settings": {"count": count, "minutes": minutes, "include_seeds": req.include_seeds,
                         "random_seed": req.random_seed, "lastfm": bool(self.lf)},
            "seeds": [s.to_dict() for s in seeds],
            "tracks": [_out(c) for c in ordered],
            "alternates": [_out(c) for c in alternates],
            "warnings": warnings,
            "stats": {
                "tracks": len(ordered),
                "duration": _dur(ordered),
                "artists": len({c.track.artist_id for c in ordered}),
                "bpm_known": sum(1 for c in ordered if c.track.bpm > 0),
                "candidates": len(pool),
                "seconds": round(time.time() - t0, 1),
                "requests": self.dz.f.requests,
            },
        }
        self.log("Lista: %d canciones, %s." % (len(ordered), fmt_duration(res["stats"]["duration"])))
        return res

    # ------------------------------------------------------------ semillas
    def _resolve_seeds(self, raw: list[str], warnings: list[str]) -> list[Track]:
        out, keys = [], set()
        for q in raw:
            q = q.strip()
            try:
                if SPOTIFY_TRACK.search(q):
                    q2 = spotify_to_query(self.dz.f, q)
                    if not q2:
                        warnings.append("No pude leer el enlace de Spotify: %s" % q)
                        continue
                    q = q2
                t = self.dz.resolve(q)
            except NetError as e:
                warnings.append("Error buscando '%s': %s" % (q, e))
                continue
            if not t:
                warnings.append("No encontrada: %s" % q)
                continue
            k = song_key(t)
            if k not in keys:
                keys.add(k)
                out.append(t)
        return out

    # ---------------------------------------------------------- candidatas
    def _add(self, cands, t: Track, w: float, reason: str, seed_idx: int) -> None:
        k = song_key(t)
        c = cands.get(k)
        if c is None:
            cands[k] = c = Cand(t)
        elif t.rank > c.track.rank and not LIVE.search(t.title):
            c.track = t  # versión más popular de la misma canción
        c.add(w, reason, seed_idx)

    def _gather(self, seeds: list[Track], cands, artist_votes, warnings) -> None:
        for i, s in enumerate(seeds):
            self.log("Buscando parecidas a %s..." % s.label())
            try:
                radio = self.dz.artist_radio(s.artist_id, 40)
                for j, t in enumerate(radio):
                    self._add(cands, t, 1.0 * (1 - j / 80), "Radio de %s" % s.artist, i)
                    artist_votes.setdefault(t.artist_id, set()).add(i)
                related = self.dz.artist_related(s.artist_id, 15)[:10]
                for k, a in enumerate(related):
                    artist_votes.setdefault(int(a["id"]), set()).add(i)
                    for j, t in enumerate(self.dz.artist_top(int(a["id"]), 5)):
                        w = 0.9 * (1 - k / 25) * (1 - j * 0.08)
                        self._add(cands, t, w, "%s suena parecido a %s" % (a.get("name", "?"), s.artist), i)
                for j, t in enumerate(self.dz.artist_top(s.artist_id, 8)):
                    self._add(cands, t, 0.55 * (1 - j * 0.04), "Otra de %s" % s.artist, i)
            except NetError as e:
                warnings.append("Deezer falló con %s: %s" % (s.artist, e))
            if self.lf:
                try:
                    sims = self.lf.similar_tracks(s.artist, VARIANT.sub("", s.title) or s.title, 50)
                except NetError as e:
                    warnings.append("Last.fm falló con %s: %s" % (s.label(), e))
                    sims = []
                sims = sims[:25]
                if sims:
                    self.log("  Last.fm: %d similares a '%s'" % (len(sims), s.title))
                for artist, title, match in sims:
                    try:
                        res = self.dz._list("/search/track", {"q": 'artist:"%s" track:"%s"' % (artist, title), "limit": 5})
                    except NetError:
                        continue
                    t = _best_match(res, artist, title)
                    if t:
                        self._add(cands, t, 1.3 * (0.4 + match), "Similar a '%s' (Last.fm)" % s.title, i)
                        artist_votes.setdefault(t.artist_id, set()).add(i)

    def _expand(self, cands, artist_votes, seeds) -> None:
        seed_artists = {s.artist_id for s in seeds}
        top = sorted((a for a in artist_votes if a not in seed_artists),
                     key=lambda a: len(artist_votes[a]), reverse=True)[:6]
        for a in top:
            try:
                for j, t in enumerate(self.dz.artist_radio(a, 25)):
                    idx = min(artist_votes[a])
                    self._add(cands, t, 0.5 * (1 - j / 50), "Radio de un artista parecido", idx)
            except NetError:
                continue

    def _tags(self, tracks: list[Track]) -> None:
        if not self.lf:
            return
        todo = [t for t in tracks if not t.tags]

        def one(t: Track) -> None:
            try:
                t.tags = self.lf.track_tags(t.artist, VARIANT.sub("", t.title) or t.title)
            except NetError:
                t.tags = []
        with ThreadPoolExecutor(max_workers=3) as ex:
            list(ex.map(one, todo))

    def _details(self, tracks: list[Track]) -> None:
        todo = [t for t in tracks if not (t.release and t.genres)]
        if not todo:
            return
        with ThreadPoolExecutor(max_workers=4) as ex:
            list(ex.map(self.dz.details, todo))

    # ------------------------------------------------------------- puntos
    @staticmethod
    def _base_score(c: Cand, p: Profile, artist_votes) -> float:
        ws = sorted(c.weights, reverse=True)
        base = sum(w * (0.5 ** i) for i, w in enumerate(ws))
        base += 0.7 * (len(c.seeds) - 1)
        votes = len(artist_votes.get(c.track.artist_id, ()))
        base += 0.3 * max(0, votes - 1)
        pop = min(1.0, c.track.rank / 1_000_000)
        target = 0.35 + 0.55 * p.popularity
        base -= 1.5 * max(0.0, target - pop)
        if p.popularity < 0.4:
            base -= 0.8 * max(0.0, pop - (target + 0.25))
        return base

    @staticmethod
    def _eff_bpm(bpm: float, p: Profile) -> float:
        """Los detectores de BPM a veces dan el doble o la mitad: elige el más lógico."""
        if not bpm or bpm <= 0:
            return 0.0
        options = [bpm, bpm * 2, bpm / 2]
        lo, hi = p.bpm or (80, 130)
        return min(options, key=lambda b: 0 if lo <= b <= hi else min(abs(b - lo), abs(b - hi)))

    def _fit_score(self, c: Cand, p: Profile, anchor: float | None, seed_genres: set) -> float | None:
        """Ajuste al uso. None = descartar."""
        s = 0.0
        t = c.track
        eb = self._eff_bpm(t.bpm, p)
        c.energy = eb or None
        tags = set(t.tags or [])
        if not p.seasonal and tags & {"christmas", "xmas", "christmas music", "holiday", "navidad"}:
            return None
        if p.seasonal and (SEASONAL.search(t.title) or SEASONAL.search(t.album or "") or "christmas" in tags):
            s += 0.8
        if eb and p.bpm:
            lo, hi = p.bpm
            dist = 0 if lo <= eb <= hi else min(abs(eb - lo), abs(eb - hi))
            if dist > 12:
                return None
            s += 0.6 if dist == 0 else -dist / 10
        elif eb and anchor:
            s -= min(0.8, abs(eb - anchor) / 40)
        elif p.bpm and not tags:
            s -= 0.25  # sin datos de ritmo: mejor las que sí sabemos que encajan
        # Energía por etiquetas (sobre todo cuando no hay BPM)
        if p.bpm and tags:
            mid = (p.bpm[0] + p.bpm[1]) / 2
            calm, energetic = bool(tags & CALM_TAGS), bool(tags & ENERGY_TAGS)
            if mid >= 112:
                s += (-1.2 if calm and not energetic else 0) + (0.4 if energetic else 0)
            elif mid <= 95:
                s += (-1.0 if energetic and not calm else 0) + (0.4 if calm else 0)
        if tags & HARD_TAGS and p.key not in ("gimnasio", "fiesta", "coche"):
            s -= 1.5
        # Coherencia de género con las semillas (evita colarse estilos ajenos)
        if seed_genres and t.genres:
            s += 0.3 if set(t.genres) & seed_genres else -0.7
        y = t.year
        if p.era and y:
            a, b = p.era
            out = 0 if a <= y <= b else min(abs(y - a), abs(y - b))
            s += 0.5 if out == 0 else -min(1.2, out / 8)
        return s

    # --------------------------------------------------------- selección
    def _select(self, pool: list[Cand], seeds: list[Cand], p: Profile, count, minutes, seed_tracks) -> list[Cand]:
        seed_artists = {s.artist_id for s in seed_tracks}
        picked = list(seeds)
        per_artist: dict[int, int] = {}
        for c in picked:
            per_artist[c.track.artist_id] = per_artist.get(c.track.artist_id, 0) + 1

        def full() -> bool:
            if count:
                return len(picked) >= count
            return _dur(picked) >= minutes * 60

        taken: set[int] = set()
        self._relaxed = 0
        for relax in (0, 1, 2):
            self._relaxed = relax
            for c in pool:
                if full():
                    return picked
                if id(c) in taken:
                    continue
                cap = p.max_per_artist + relax + (1 if c.track.artist_id in seed_artists else 0)
                if per_artist.get(c.track.artist_id, 0) >= cap:
                    continue
                picked.append(c)
                taken.add(id(c))
                per_artist[c.track.artist_id] = per_artist.get(c.track.artist_id, 0) + 1
        return picked

    # ------------------------------------------------------------- orden
    @staticmethod
    def _order(picked: list[Cand], p: Profile, rnd: random.Random) -> list[Cand]:
        if not picked:
            return []
        known = [c.energy for c in picked if c.energy]
        med = statistics.median(known) if known else 110.0
        en = {id(c): (c.energy or med) for c in picked}
        n = len(picked)
        if p.flow == "subida":
            seq = sorted(picked, key=lambda c: en[id(c)] + rnd.uniform(-4, 4))
        elif p.flow == "bajada":
            seq = sorted(picked, key=lambda c: -en[id(c)] + rnd.uniform(-4, 4))
        elif p.flow == "ola":
            ranked = sorted(picked, key=lambda c: en[id(c)])
            q = {id(c): i / max(1, n - 1) for i, c in enumerate(ranked)}
            period = 8
            left, seq = list(picked), []
            for i in range(n):
                target = 0.5 - 0.4 * math.cos(2 * math.pi * i / period)
                best = min(left, key=lambda c: abs(q[id(c)] - target) + rnd.uniform(0, 0.08))
                seq.append(best)
                left.remove(best)
        else:  # plana: mezcla por bloques manteniendo las mejores repartidas
            seq = sorted(picked, key=lambda c: -c.score)
            blocks = [seq[i:i + 6] for i in range(0, n, 6)]
            for b in blocks:
                rnd.shuffle(b)
            seq = [c for b in blocks for c in b]
        # Abrir con una semilla (marca el tono que pidió el cliente) y repartir el resto
        if p.flow in ("plana", "ola"):
            seeds = [c for c in seq if c.is_seed]
            if seeds:
                rest = [c for c in seq if not c.is_seed]
                step = len(seq) / len(seeds)
                for k, c in enumerate(seeds):
                    rest.insert(min(len(rest), round(k * step)), c)
                seq = rest
        return _spread_artists(seq)


def _spread_artists(seq: list[Cand]) -> list[Cand]:
    seq = list(seq)
    for i in range(1, len(seq)):
        if seq[i].track.artist_id == seq[i - 1].track.artist_id:
            for j in range(i + 1, len(seq)):
                ok_prev = seq[j].track.artist_id != seq[i - 1].track.artist_id
                ok_next = i + 1 >= len(seq) or seq[j].track.artist_id != seq[i + 1].track.artist_id
                if ok_prev and ok_next:
                    seq[i], seq[j] = seq[j], seq[i]
                    break
    return seq


def _dur(cs: list[Cand]) -> int:
    return sum(c.track.duration or 210 for c in cs)


def _out(c: Cand) -> dict:
    d = c.track.to_dict()
    d["reason"] = c.reason()
    d["score"] = round(c.score, 3) if not c.is_seed else None
    d["is_seed"] = c.is_seed
    d["bpm_used"] = round(c.energy) if c.energy else None
    return d


def fmt_duration(sec: int) -> str:
    h, m = divmod(int(sec) // 60, 60)
    return ("%d h %02d min" % (h, m)) if h else ("%d min" % m)


def _auto_title(req: Request, p: Profile) -> str:
    base = req.client.strip() or p.name
    return "%s · %s" % (base, time.strftime("%d-%m-%Y"))
