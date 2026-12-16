"""Exportar una playlist generada: TXT, CSV, M3U8, JSON y ficha HTML para el cliente."""
from __future__ import annotations

import csv
import html
import io
import json
import os
import re
import time
import urllib.parse

from .engine import fmt_duration

FORMATS = ("txt", "csv", "m3u8", "json", "html")


def spotify_search(t: dict) -> str:
    return "https://open.spotify.com/search/" + urllib.parse.quote("%s %s" % (t["artist"], _clean(t["title"])))


def youtube_search(t: dict) -> str:
    return "https://www.youtube.com/results?search_query=" + urllib.parse.quote_plus("%s %s" % (t["artist"], t["title"]))


def _clean(title: str) -> str:
    return re.sub(r"\s*[\(\[][^\)\]]*(remaster|version|versión|edit|mono|stereo)[^\)\]]*[\)\]]", "", title, flags=re.I)


def to_txt(pl: dict) -> str:
    return "\n".join("%s - %s" % (t["artist"], t["title"]) for t in pl["tracks"]) + "\n"


def to_csv(pl: dict) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(["#", "Artista", "Título", "Álbum", "Duración", "BPM", "Año", "Explícita", "Motivo", "Deezer", "Buscar en Spotify"])
    for i, t in enumerate(pl["tracks"], 1):
        w.writerow([i, t["artist"], t["title"], t.get("album", ""), _mmss(t.get("duration", 0)),
                    t.get("bpm_used") or "", (t.get("release") or "")[:4], "sí" if t.get("explicit") else "no",
                    t.get("reason", ""), t.get("link", ""), spotify_search(t)])
    return "﻿" + buf.getvalue()  # BOM para que Excel lea bien las tildes


def to_m3u8(pl: dict) -> str:
    lines = ["#EXTM3U", "#PLAYLIST:%s" % pl.get("title", "")]
    for t in pl["tracks"]:
        lines.append("#EXTINF:%d,%s - %s" % (t.get("duration", 0), t["artist"], t["title"]))
        lines.append(t.get("link", ""))
    return "\n".join(lines) + "\n"


def to_json(pl: dict) -> str:
    return json.dumps(pl, ensure_ascii=False, indent=2)


def to_html(pl: dict) -> str:
    e = html.escape
    rows = []
    for i, t in enumerate(pl["tracks"], 1):
        cover = '<img src="%s" alt="" loading="lazy">' % e(t["cover"]) if t.get("cover") else '<span class="nocover"></span>'
        prev = ('<button class="play" data-src="%s" aria-label="Escuchar 30 segundos">▶</button>' % e(t["preview"])) if t.get("preview") else ""
        rows.append(
            '<li>%s<span class="n">%02d</span>%s<div class="tt"><b>%s</b><span>%s%s</span></div>'
            '<span class="d">%s</span><a href="%s" target="_blank" rel="noopener">Spotify</a>'
            '<a href="%s" target="_blank" rel="noopener">Deezer</a><a href="%s" target="_blank" rel="noopener">YouTube</a></li>'
            % (prev, i, cover, e(t["title"]), e(t["artist"]),
               ' <em>E</em>' if t.get("explicit") else "", _mmss(t.get("duration", 0)),
               e(spotify_search(t)), e(t.get("link", "")), e(youtube_search(t))))
    st = pl.get("stats", {})
    sub = " · ".join(x for x in [pl.get("profile", {}).get("name", ""),
                                 "%d canciones" % len(pl["tracks"]),
                                 fmt_duration(st.get("duration", 0)),
                                 "%d artistas" % st.get("artists", 0)] if x)
    return _HTML % {"title": e(pl.get("title", "Playlist")), "sub": e(sub),
                    "brief": e(pl.get("brief") or ""), "rows": "\n".join(rows),
                    "date": e(pl.get("created", ""))}


def _mmss(s: int) -> str:
    s = int(s or 0)
    return "%d:%02d" % (s // 60, s % 60)


def safe_name(s: str) -> str:
    s = re.sub(r"[^\w\- ]+", "", s or "", flags=re.U).strip().replace(" ", "-")
    s = re.sub(r"-{2,}", "-", s)
    return s[:60] or "playlist"


def export(pl: dict, out_dir: str, formats=FORMATS) -> list[str]:
    folder = os.path.join(out_dir, time.strftime("%Y%m%d-%H%M%S") + "-" + safe_name(pl.get("client") or pl.get("profile", {}).get("name") or "playlist"))
    os.makedirs(folder, exist_ok=True)
    base = safe_name(pl.get("title"))
    fns = {"txt": to_txt, "csv": to_csv, "m3u8": to_m3u8, "json": to_json, "html": to_html}
    paths = []
    for f in formats:
        if f not in fns:
            continue
        p = os.path.join(folder, "%s.%s" % (base, f))
        with open(p, "w", encoding="utf-8", newline="") as fh:
            fh.write(fns[f](pl))
        paths.append(p)
    return paths


_HTML = """<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>%(title)s</title>
<style>
:root{--bg:#0b0d12;--panel:#12151d;--line:#232836;--tx:#e9ecf2;--mut:#8b93a7;--acc:#55f6ff}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--tx);font:15px/1.45 system-ui,Segoe UI,Roboto,sans-serif}
.wrap{max-width:860px;margin:0 auto;padding:32px 18px 60px}
h1{margin:0 0 4px;font-size:28px}.sub{color:var(--mut)}.brief{margin:14px 0 22px;padding:12px 14px;border-left:3px solid var(--acc);background:var(--panel);color:#cfd5e2}
ol{list-style:none;margin:0;padding:0}li{display:flex;align-items:center;gap:12px;padding:8px 10px;border-bottom:1px solid var(--line)}
li:hover{background:var(--panel)}img,.nocover{width:46px;height:46px;border-radius:6px;flex:none;background:#222}
.n{width:24px;color:var(--mut);font-variant-numeric:tabular-nums;text-align:right}.tt{flex:1;min-width:0;display:flex;flex-direction:column}
.tt b,.tt span{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.tt span{color:var(--mut);font-size:13px}
em{font-style:normal;font-size:10px;background:#444;border-radius:3px;padding:0 4px;margin-left:4px}
.d{color:var(--mut);font-variant-numeric:tabular-nums}a{color:var(--acc);font-size:12px;text-decoration:none}a:hover{text-decoration:underline}
.play{width:30px;height:30px;border-radius:50%%;border:1px solid var(--line);background:transparent;color:var(--tx);cursor:pointer;flex:none}
.play.on{background:var(--acc);color:#000}footer{margin-top:26px;color:var(--mut);font-size:12px}
@media(max-width:600px){li a:not(:first-of-type){display:none}}
</style></head><body><div class="wrap">
<h1>%(title)s</h1><div class="sub">%(sub)s · %(date)s</div>
<div class="brief">%(brief)s</div>
<ol>
%(rows)s
</ol>
<footer>Avances de 30 s cortesía de Deezer. Enlaces de Spotify y YouTube son búsquedas.</footer>
</div>
<script>
let a=new Audio(),cur=null;document.querySelectorAll('.brief').forEach(b=>{if(!b.textContent.trim())b.remove()});
document.querySelectorAll('.play').forEach(b=>b.onclick=()=>{if(cur===b){a.pause();b.classList.remove('on');cur=null;return}
if(cur)cur.classList.remove('on');a.src=b.dataset.src;a.play();b.classList.add('on');cur=b});
a.onended=()=>{if(cur)cur.classList.remove('on');cur=null};
</script></body></html>
"""
