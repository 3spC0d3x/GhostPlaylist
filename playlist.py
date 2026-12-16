#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-AllRightsReserved
"""GhostPlaylist — línea de comandos.

Ejemplos:
  python playlist.py crear -s "Queen - Don't Stop Me Now" -s "ABBA - Dancing Queen" \
      --uso "bar de tapas, animado, canciones conocidas" -n 40 --cliente "Bar Paco"
  python playlist.py crear -s "..." --minutos 120 --perfil restaurante --json
  python playlist.py buscar "rosalia despecha"
  python playlist.py perfiles
  python playlist.py servidor          (abre la app en el navegador)
"""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ghostplaylist import __version__  # noqa: E402
from ghostplaylist.app import OUT, build, load_config, save_config  # noqa: E402
from ghostplaylist.contexts import PROFILES, interpret  # noqa: E402
from ghostplaylist.engine import Request, fmt_duration  # noqa: E402
from ghostplaylist.export import FORMATS, export  # noqa: E402
from ghostplaylist.net import NetError  # noqa: E402


def _utf8() -> None:
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass


def _yesno(v: str | None):
    if v is None:
        return None
    return v.lower() in ("si", "sí", "s", "yes", "y", "1", "true")


def cmd_crear(a) -> int:
    quiet = a.json
    eng = build(log=None if quiet else (lambda m: print("  · " + m, file=sys.stderr)), use_cache=not a.sin_cache)
    seeds = list(a.semilla or [])
    if a.semillas_archivo:
        with open(a.semillas_archivo, encoding="utf-8") as f:
            seeds += [l.strip() for l in f if l.strip() and not l.startswith("#")]
    req = Request(seeds=seeds, count=a.n, minutes=a.minutos, brief=a.uso or "", profile=a.perfil,
                  client=a.cliente or "", title=a.titulo or "", include_seeds=not a.sin_semillas,
                  explicit=_yesno(a.explicitas), max_per_artist=a.max_artista, popularity=a.popularidad,
                  flow=a.flujo, exclude_artists=a.excluir or [], random_seed=a.aleatorio)
    try:
        pl = eng.generate(req)
    except (ValueError, NetError) as e:
        print("ERROR: %s" % e, file=sys.stderr)
        return 2
    paths = [] if a.no_guardar else export(pl, a.salida or OUT, [f for f in a.formatos.split(",") if f])
    if a.json:
        pl["files"] = paths
        if not a.con_alternativas:
            pl.pop("alternates", None)
        print(json.dumps(pl, ensure_ascii=False, indent=2))
        return 0
    print("\n%s  (%s, %s)" % (pl["title"], pl["profile"]["name"], fmt_duration(pl["stats"]["duration"])))
    for i, t in enumerate(pl["tracks"], 1):
        extra = ("%s BPM" % t["bpm_used"]) if t.get("bpm_used") else ""
        print("%3d. %s - %s  [%s] %s" % (i, t["artist"], t["title"], t["reason"], extra))
    for w in pl["warnings"]:
        print("AVISO: " + w, file=sys.stderr)
    if paths:
        print("\nGuardado en: %s" % os.path.dirname(paths[0]))
    return 0


def cmd_buscar(a) -> int:
    eng = build()
    try:
        res = eng.dz.search(" ".join(a.texto), limit=a.n)
    except NetError as e:
        print("ERROR: %s" % e, file=sys.stderr)
        return 2
    if a.json:
        print(json.dumps([t.to_dict() for t in res], ensure_ascii=False, indent=2))
    else:
        for t in res:
            print("%s  (%s, %d:%02d)%s" % (t.label(), t.album, t.duration // 60, t.duration % 60, " [E]" if t.explicit else ""))
    return 0


def cmd_perfiles(a) -> int:
    if a.json:
        print(json.dumps([p.to_dict() for p in PROFILES.values()], ensure_ascii=False, indent=2))
        return 0
    for p in PROFILES.values():
        bpm = "%d-%d BPM" % p.bpm if p.bpm else "tempo libre"
        print("%-12s %-24s %-13s %s" % (p.key, p.name, bpm, p.description))
    return 0


def cmd_entender(a) -> int:
    b = interpret(" ".join(a.texto), a.perfil)
    print(json.dumps({"profile": b.profile.to_dict(), "count": b.count, "minutes": b.minutes}, ensure_ascii=False, indent=2))
    return 0


def cmd_lastfm(a) -> int:
    cfg = load_config()
    cfg["lastfm_api_key"] = a.clave.strip()
    save_config(cfg)
    eng = build()
    ok = eng.lf.check() if eng.lf else False
    print("Clave guardada en config.local.json. Prueba: %s" % ("OK" if ok else "NO funciona"))
    return 0 if ok else 1


def cmd_servidor(a) -> int:
    from ghostplaylist.server import serve
    return serve(port=a.puerto, open_browser=not a.no_abrir)


def main(argv=None) -> int:
    _utf8()
    ap = argparse.ArgumentParser(prog="playlist", description="GhostPlaylist %s: playlists a partir de canciones semilla." % __version__)
    sub = ap.add_subparsers(dest="cmd")

    c = sub.add_parser("crear", help="crear una playlist")
    c.add_argument("-s", "--semilla", action="append", help="canción semilla: 'Artista - Título' o enlace de Spotify/Deezer (repetible)")
    c.add_argument("--semillas-archivo", help="archivo de texto con una semilla por línea")
    c.add_argument("-n", type=int, help="número de canciones (por defecto 30)")
    c.add_argument("--minutos", type=int, help="duración objetivo en minutos (en vez de -n)")
    c.add_argument("-u", "--uso", help="para qué es, en texto libre: 'bar de tapas, tranquilo, años 80'")
    c.add_argument("-p", "--perfil", default="auto", choices=["auto"] + list(PROFILES), help="perfil de uso (auto = deducir del texto)")
    c.add_argument("--cliente", help="nombre del cliente")
    c.add_argument("--titulo", help="título de la playlist")
    c.add_argument("--sin-semillas", action="store_true", help="no incluir las semillas en la lista")
    c.add_argument("--explicitas", choices=["si", "no"], help="permitir letras explícitas")
    c.add_argument("--max-artista", type=int, help="máximo de canciones por artista")
    c.add_argument("--popularidad", type=float, help="0 = descubrir ... 1 = solo éxitos")
    c.add_argument("--flujo", choices=["plana", "ola", "subida", "bajada"], help="cómo evoluciona la energía")
    c.add_argument("--excluir", action="append", help="artista a excluir (repetible)")
    c.add_argument("--aleatorio", type=int, help="semilla aleatoria (mismo número = misma lista)")
    c.add_argument("--formatos", default=",".join(FORMATS), help="formatos a guardar: " + ",".join(FORMATS))
    c.add_argument("--salida", help="carpeta de salida (por defecto ./playlists)")
    c.add_argument("--no-guardar", action="store_true", help="no guardar archivos")
    c.add_argument("--json", action="store_true", help="imprimir el resultado en JSON (para automatizar)")
    c.add_argument("--con-alternativas", action="store_true", help="incluir canciones de reserva en el JSON")
    c.add_argument("--sin-cache", action="store_true", help="no usar la caché local")
    c.set_defaults(fn=cmd_crear)

    b = sub.add_parser("buscar", help="buscar canciones")
    b.add_argument("texto", nargs="+")
    b.add_argument("-n", type=int, default=10)
    b.add_argument("--json", action="store_true")
    b.set_defaults(fn=cmd_buscar)

    pf = sub.add_parser("perfiles", help="ver perfiles de uso")
    pf.add_argument("--json", action="store_true")
    pf.set_defaults(fn=cmd_perfiles)

    en = sub.add_parser("entender", help="ver cómo se interpreta un encargo")
    en.add_argument("texto", nargs="+")
    en.add_argument("-p", "--perfil", default="auto")
    en.set_defaults(fn=cmd_entender)

    lf = sub.add_parser("lastfm", help="guardar la clave gratuita de Last.fm")
    lf.add_argument("clave")
    lf.set_defaults(fn=cmd_lastfm)

    sv = sub.add_parser("servidor", help="abrir la app en el navegador")
    sv.add_argument("--puerto", type=int)
    sv.add_argument("--no-abrir", action="store_true")
    sv.set_defaults(fn=cmd_servidor)

    a = ap.parse_args(argv)
    if not a.cmd:
        ap.print_help()
        return 0
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
