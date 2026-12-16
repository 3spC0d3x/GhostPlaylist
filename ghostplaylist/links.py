"""Acepta enlaces de Spotify como semilla leyendo su vista previa pública
(título de la página), como haría WhatsApp al pegar el enlace. No usa la API
de Spotify ni ninguna cuenta."""
from __future__ import annotations

import html
import re

from .net import Fetcher, get_text

SPOTIFY_TRACK = re.compile(r"open\.spotify\.com/(?:intl-[a-z]{2}/)?track/([A-Za-z0-9]{22})")


def spotify_to_query(fetcher: Fetcher, url: str) -> str | None:
    m = SPOTIFY_TRACK.search(url or "")
    if not m:
        return None
    page = get_text(fetcher, "https://open.spotify.com/track/%s" % m.group(1))
    return parse_spotify_page(page)


def parse_spotify_page(page: str) -> str | None:
    og_title = _meta(page, "og:title")
    og_desc = _meta(page, "og:description")
    # og:description suele ser "Artista · Álbum · Song · 1975"
    if og_title and og_desc and "·" in og_desc:
        artist = og_desc.split("·")[0].strip()
        if artist:
            return "%s - %s" % (artist, og_title)
    m = re.search(r"<title>(.*?)</title>", page or "", re.S | re.I)
    if m:
        t = html.unescape(m.group(1)).strip()
        # "Bohemian Rhapsody - song and lyrics by Queen | Spotify"
        # "Bohemian Rhapsody - canción y letra de Queen | Spotify"
        mm = re.match(r"(.+?)\s+-\s+(?:song and lyrics by|song by|canci[oó]n y letra de|canci[oó]n de)\s+(.+?)\s*\|\s*Spotify", t, re.I)
        if mm:
            return "%s - %s" % (mm.group(2).split(",")[0].strip(), mm.group(1).strip())
    return og_title or None


def _meta(page: str, prop: str) -> str:
    m = re.search(r'<meta[^>]+property="%s"[^>]+content="([^"]*)"' % re.escape(prop), page or "", re.I)
    if not m:
        m = re.search(r'<meta[^>]+content="([^"]*)"[^>]+property="%s"' % re.escape(prop), page or "", re.I)
    return html.unescape(m.group(1)).strip() if m else ""
