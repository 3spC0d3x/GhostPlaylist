"""Configuración y montaje de las piezas (rutas, caché, clientes)."""
from __future__ import annotations

import json
import os
from typing import Callable

from .deezer import Deezer
from .engine import Engine
from .lastfm import LastFM
from .net import Fetcher

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.path.join(ROOT, "config.local.json")   # no se sube a GitHub
CACHE = os.path.join(ROOT, "datos", "cache")
OUT = os.path.join(ROOT, "playlists")
HISTORY = os.path.join(ROOT, "datos", "historial")


def load_config() -> dict:
    cfg = {"lastfm_api_key": "", "port": 8660}
    try:
        with open(CONFIG, "r", encoding="utf-8") as f:
            cfg.update(json.load(f))
    except (OSError, ValueError):
        pass
    env = os.environ.get("LASTFM_API_KEY")
    if env:
        cfg["lastfm_api_key"] = env
    return cfg


def save_config(cfg: dict) -> None:
    tmp = CONFIG + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    os.replace(tmp, CONFIG)


def build(log: Callable[[str], None] | None = None, use_cache: bool = True) -> Engine:
    cfg = load_config()
    f = Fetcher(CACHE if use_cache else None)
    return Engine(Deezer(f), LastFM(f, cfg.get("lastfm_api_key", "")), log)
