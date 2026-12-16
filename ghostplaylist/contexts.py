"""Perfiles de uso (para qué es la playlist) y lectura del texto libre del encargo."""
from __future__ import annotations

import re
from dataclasses import dataclass, field, asdict, replace

from .deezer import norm


@dataclass
class Profile:
    key: str
    name: str
    description: str
    bpm: tuple[int, int] | None = None   # rango de tempo ideal
    explicit_ok: bool = False            # permitir letras explícitas
    max_per_artist: int = 2              # sin contar semillas
    popularity: float = 0.5              # 0 = descubrir, 1 = solo éxitos
    flow: str = "plana"                  # plana | subida | bajada | ola
    min_duration: int = 100              # s, quita intros y cortes
    max_duration: int = 480              # s, quita versiones eternas
    era: tuple[int, int] | None = None   # años preferidos (suave)
    seasonal: bool = False               # permitir canciones de Navidad
    keywords: tuple[str, ...] = ()
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        d = asdict(self)
        d.pop("keywords", None)
        return d


PROFILES: dict[str, Profile] = {p.key: p for p in [
    Profile("general", "General", "Equilibrada, sin explícitas, artistas variados.",
            None, False, 2, 0.5, "ola"),
    Profile("bar", "Bar / tapas", "Ambiente animado pero que deje hablar. Canciones conocidas.",
            (92, 128), False, 2, 0.75, "ola",
            keywords=("bar", "tapas", "pub", "cerveceria", "taberna", "chiringuito")),
    Profile("restaurante", "Restaurante / cena", "Fondo suave y elegante, nada que moleste al comer.",
            (68, 110), False, 2, 0.45, "plana", 120, 420,
            keywords=("restaurante", "cena", "comida", "comidas", "brunch", "almuerzo", "gastro")),
    Profile("cafeteria", "Cafetería", "Tranquila, cálida, para estar a gusto.",
            (72, 112), False, 2, 0.5, "plana",
            keywords=("cafeteria", "cafe", "coffee", "merienda", "desayuno", "pasteleria", "panaderia")),
    Profile("tienda", "Tienda / comercio", "Ritmo constante y positivo, canciones reconocibles.",
            (98, 128), False, 2, 0.8, "plana",
            keywords=("tienda", "comercio", "boutique", "ropa", "local", "negocio", "showroom", "escaparate")),
    Profile("peluqueria", "Peluquería / barbería", "Actual, con ritmo, buen rollo.",
            (90, 126), False, 2, 0.75, "ola",
            keywords=("peluqueria", "barberia", "barber", "estetica", "unas", "salon")),
    Profile("gimnasio", "Gimnasio / entrenar", "Mucha energía y ritmo alto que va subiendo.",
            (120, 155), False, 2, 0.65, "subida", 120, 420,
            keywords=("gimnasio", "gym", "entrenar", "entreno", "crossfit", "correr", "running", "spinning", "pesas")),
    Profile("fiesta", "Fiesta / discoteca", "Para bailar: empieza arriba y va a más.",
            (112, 132), True, 2, 0.85, "subida",
            keywords=("fiesta", "discoteca", "bailar", "baile", "party", "fiestas", "noche", "botellon", "after")),
    Profile("boda", "Boda / celebración", "Para todas las edades, clásicos que todo el mundo canta.",
            (90, 128), False, 2, 0.9, "ola",
            keywords=("boda", "bodas", "celebracion", "comunion", "bautizo", "aniversario", "evento", "eventos")),
    Profile("cumple", "Cumpleaños / familiar", "Alegre y sin letras explícitas, apta para niños.",
            (95, 130), False, 2, 0.85, "ola",
            keywords=("cumple", "cumpleanos", "familia", "familiar", "ninos", "infantil", "chiquillos")),
    Profile("relax", "Relax / spa", "Muy tranquila, sin sobresaltos.",
            (50, 96), False, 2, 0.3, "plana", 120, 600,
            keywords=("relax", "spa", "masaje", "masajes", "yoga", "meditar", "meditacion", "dormir", "zen")),
    Profile("trabajo", "Trabajo / estudio", "Fondo para concentrarse, constante.",
            (70, 112), False, 2, 0.4, "plana", 120, 600,
            keywords=("trabajo", "oficina", "estudiar", "estudio", "concentrarse", "concentracion", "coworking")),
    Profile("terraza", "Terraza / chill", "Buen rollo, atardecer, ni muy lenta ni muy rápida.",
            (84, 118), False, 2, 0.55, "ola",
            keywords=("terraza", "chill", "atardecer", "piscina", "playa", "verano", "sunset", "lounge")),
    Profile("coche", "Coche / viaje", "Para cantar en el camino, con altibajos.",
            (88, 132), True, 2, 0.7, "ola",
            keywords=("coche", "viaje", "carretera", "conducir", "furgo", "roadtrip")),
]}


def get_profile(key: str | None) -> Profile:
    return replace(PROFILES.get(key or "general", PROFILES["general"]), notes=[])


def detect_profile_key(text: str) -> str | None:
    words = set(norm(text).split())
    best, hits = None, 0
    for p in PROFILES.values():
        h = sum(1 for k in p.keywords if k in words)
        if h > hits:
            best, hits = p.key, h
    return best


_NUM_WORDS = {"diez": 10, "quince": 15, "veinte": 20, "treinta": 30, "cuarenta": 40,
              "cincuenta": 50, "cien": 100, "una": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5}


@dataclass
class Brief:
    """Lo que se entiende del encargo escrito."""
    profile: Profile
    count: int | None = None
    minutes: int | None = None


def interpret(text: str, base_key: str | None = None) -> Brief:
    """Lee el encargo ("bar de tapas, tranquilo, sin tacos, 2 horas") y ajusta el perfil."""
    t = norm(text)
    key = base_key if base_key and base_key != "auto" else (detect_profile_key(text) or "general")
    p = get_profile(key)
    notes = ["Perfil: %s" % p.name]

    def has(pattern: str) -> bool:
        return re.search(pattern, t) is not None

    def shift_bpm(delta: int) -> None:
        lo, hi = p.bpm or (85, 125)
        p.bpm = (max(50, lo + delta), max(70, hi + delta))

    if has(r"\b(tranquil\w*|suave\w*|relajad\w*|calmad\w*|lent\w*|bajit\w*|de fondo|fondo|acustic\w*)\b"):
        shift_bpm(-12)
        p.popularity = max(0.0, p.popularity - 0.05)
        if p.flow in ("subida", "ola"):
            p.flow = "plana"
        notes.append("Más tranquila")
    if has(r"\b(animad\w*|marcha|caner\w*|energi\w*|movid\w*|rapid\w*|cachond\w*|potente|bailable\w*|con ritmo)\b"):
        shift_bpm(+10)
        notes.append("Más animada")
    if has(r"\b(sin (palabrotas|tacos|explicit\w*|groserias)|para (ninos|toda la familia|todos los publicos)|apta)\b"):
        p.explicit_ok = False
        notes.append("Sin letras explícitas")
    elif has(r"\b(con explicit\w*|explicitas? (si|vale|ok)|da igual (las )?letras)\b"):
        p.explicit_ok = True
        notes.append("Explícitas permitidas")
    if has(r"\b(conocid\w*|exitos|hits|comercial\w*|top|famos\w*|que todo el mundo)\b"):
        p.popularity = min(1.0, p.popularity + 0.25)
        notes.append("Prioriza canciones conocidas")
    if has(r"\b(descubrir|poco conocid\w*|underground|alternativ\w*|indie|nicho|diferente\w*|no tan conocid\w*)\b"):
        p.popularity = max(0.0, p.popularity - 0.3)
        notes.append("Más descubrimiento, menos éxitos")
    if has(r"\b(variad\w*|muchos artistas|no repetir)\b"):
        p.max_per_artist = 1
        notes.append("Máximo 1 canción por artista")

    if has(r"\b(navidad\w*|navideñ\w*|navideri\w*|christmas|xmas|nochebuena|nochevieja|reyes|villancico\w*)\b") or "navide" in t:
        p.seasonal = True
        notes.append("Con canciones navideñas")

    era = _detect_era(t)
    if era:
        p.era = era
        notes.append("Época preferida: %d-%d" % era)

    if has(r"\b(que vaya subiendo|ir subiendo|de menos a mas|calentar)\b"):
        p.flow = "subida"
    elif has(r"\b(que vaya bajando|de mas a menos|final tranquilo|cierre)\b"):
        p.flow = "bajada"

    count = minutes = None
    m = re.search(r"\b(\d{1,3}|%s) (canciones|temas|cortes|tracks)\b" % "|".join(_NUM_WORDS), t)
    if m:
        count = _num(m.group(1))
    m = re.search(r"\b(\d{1,2}(?: y media)?|%s)(?: y media)? (horas?|h)\b" % "|".join(_NUM_WORDS), t)
    if m:
        minutes = int(_num(m.group(1).replace(" y media", "")) * 60 + (30 if "media" in m.group(0) else 0))
    else:
        m = re.search(r"\b(\d{2,3}) (minutos|min)\b", t)
        if m:
            minutes = int(m.group(1))
    if p.bpm:
        notes.append("Tempo ideal %d-%d BPM" % p.bpm)
    p.notes = notes
    return Brief(p, count, minutes)


def _num(s: str) -> int:
    return _NUM_WORDS.get(s, None) or int(s)


def _detect_era(t: str) -> tuple[int, int] | None:
    m = re.search(r"\b(?:anos|decada de los|los) ?(60|70|80|90)\b|\b(60|70|80|90)s\b|\b(sesenter\w*|setenter\w*|ochenter\w*|noventer\w*)\b", t)
    if m:
        g = m.group(1) or m.group(2)
        if not g:
            g = {"se": "60", "set": "70", "oc": "80", "no": "90"}[
                "set" if m.group(3).startswith("set") else m.group(3)[:2]]
        d = 1900 + int(g)
        return d, d + 9
    if re.search(r"\b(anos 2000|dosmiler\w*|2000s)\b", t):
        return 2000, 2009
    if re.search(r"\b(actual\w*|reciente\w*|nuev\w*|de ahora|moderna?s?|ultim\w*)\b", t):
        return 2019, 2030
    m = re.search(r"\b(19[5-9]\d|20[0-3]\d)\b", t)
    if m:
        y = int(m.group(1))
        return y - 3, y + 3
    return None
