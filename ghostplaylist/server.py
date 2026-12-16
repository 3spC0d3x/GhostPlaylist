"""App local en el navegador: servidor solo en 127.0.0.1 con token por sesión."""
from __future__ import annotations

import json
import os
import secrets
import socket
import subprocess
import sys
import threading
import time
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from . import __version__
from .app import HISTORY, OUT, ROOT, build, load_config, save_config
from .contexts import PROFILES, interpret
from .engine import Request
from .export import FORMATS, export, safe_name
from .net import NetError

WEB = os.path.join(ROOT, "web")
TOKEN = secrets.token_urlsafe(18)
JOBS: dict[str, dict] = {}
JOBS_LOCK = threading.Lock()
MIME = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
        ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png", ".ico": "image/x-icon"}


def _run_job(job_id: str, req: Request) -> None:
    job = JOBS[job_id]

    def log(m: str) -> None:
        job["log"].append(m)

    try:
        pl = build(log=log).generate(req)
        _save_history(pl)
        job["result"] = pl
        job["state"] = "ok"
    except (ValueError, NetError) as e:
        job["error"] = str(e)
        job["state"] = "error"
    except Exception as e:  # noqa: BLE001 - se informa en la interfaz
        job["error"] = "Error inesperado: %r" % e
        job["state"] = "error"


def _save_history(pl: dict) -> str:
    os.makedirs(HISTORY, exist_ok=True)
    name = time.strftime("%Y%m%d-%H%M%S") + "-" + safe_name(pl.get("client") or pl.get("profile", {}).get("name") or "playlist") + ".json"
    p = os.path.join(HISTORY, name)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(pl, f, ensure_ascii=False)
    pl["history_id"] = name
    return p


def _list_history() -> list[dict]:
    if not os.path.isdir(HISTORY):
        return []
    out = []
    for n in sorted(os.listdir(HISTORY), reverse=True)[:100]:
        if not n.endswith(".json"):
            continue
        try:
            with open(os.path.join(HISTORY, n), encoding="utf-8") as f:
                pl = json.load(f)
        except (OSError, ValueError):
            continue
        out.append({"id": n, "title": pl.get("title"), "client": pl.get("client"), "created": pl.get("created"),
                    "tracks": len(pl.get("tracks", [])), "profile": pl.get("profile", {}).get("name")})
    return out


class Handler(BaseHTTPRequestHandler):
    server_version = "GhostPlaylist/" + __version__

    def log_message(self, *a):  # silencio en consola
        pass

    # --- utilidades
    def _send(self, code: int, body: bytes, ctype: str = "application/json; charset=utf-8") -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code: int = 200) -> None:
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"))

    def _host_ok(self) -> bool:
        host = (self.headers.get("Host") or "").split(":")[0]
        return host in ("127.0.0.1", "localhost")

    def _auth(self) -> bool:
        return secrets.compare_digest(self.headers.get("X-Token", ""), TOKEN)

    def _body(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        if n > 2_000_000:
            raise ValueError("Petición demasiado grande")
        raw = self.rfile.read(n) if n else b"{}"
        d = json.loads(raw.decode("utf-8") or "{}")
        if not isinstance(d, dict):
            raise ValueError("JSON no válido")
        return d

    # --- GET
    def do_GET(self):
        if not self._host_ok():
            return self._send(403, b"forbidden", "text/plain")
        u = urlsplit(self.path)
        if not u.path.startswith("/api/"):
            return self._static(u.path)
        if not self._auth():
            return self._json({"error": "token"}, 401)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        try:
            if u.path == "/api/buscar":
                res = build().dz.search(q.get("q", ""), limit=min(15, int(q.get("n", 8))))
                return self._json([t.to_dict() for t in res])
            if u.path == "/api/perfiles":
                return self._json([p.to_dict() for p in PROFILES.values()])
            if u.path == "/api/entender":
                b = interpret(q.get("texto", ""), q.get("perfil") or "auto")
                return self._json({"profile": b.profile.to_dict(), "count": b.count, "minutes": b.minutes})
            if u.path == "/api/trabajo":
                job = JOBS.get(q.get("id", ""))
                if not job:
                    return self._json({"error": "no existe"}, 404)
                since = int(q.get("desde", 0))
                return self._json({"state": job["state"], "log": job["log"][since:], "n": len(job["log"]),
                                   "result": job.get("result"), "error": job.get("error")})
            if u.path == "/api/historial":
                return self._json(_list_history())
            if u.path == "/api/historial/ver":
                name = os.path.basename(q.get("id", ""))
                p = os.path.join(HISTORY, name)
                if not name.endswith(".json") or not os.path.isfile(p):
                    return self._json({"error": "no existe"}, 404)
                with open(p, encoding="utf-8") as f:
                    return self._json(json.load(f))
            if u.path == "/api/ajustes":
                cfg = load_config()
                return self._json({"lastfm": bool(cfg.get("lastfm_api_key")), "version": __version__})
        except NetError as e:
            return self._json({"error": str(e)}, 502)
        except ValueError as e:
            return self._json({"error": str(e)}, 400)
        return self._json({"error": "ruta"}, 404)

    def _static(self, path: str) -> None:
        if path in ("/", ""):
            path = "/index.html"
        p = os.path.normpath(os.path.join(WEB, path.lstrip("/")))
        if not p.startswith(WEB + os.sep) or not os.path.isfile(p):
            return self._send(404, b"no encontrado", "text/plain")
        with open(p, "rb") as f:
            body = f.read()
        if p.endswith("index.html"):
            body = body.replace(b"__TOKEN__", TOKEN.encode())
        self._send(200, body, MIME.get(os.path.splitext(p)[1], "application/octet-stream"))

    # --- POST
    def do_POST(self):
        if not self._host_ok() or not self._auth():
            return self._json({"error": "token"}, 401)
        u = urlsplit(self.path)
        try:
            d = self._body()
            if u.path == "/api/crear":
                req = Request.from_dict(d)
                if not req.seeds:
                    return self._json({"error": "Pon al menos una canción semilla."}, 400)
                jid = uuid.uuid4().hex
                with JOBS_LOCK:
                    JOBS[jid] = {"state": "run", "log": [], "t": time.time()}
                    for k in [k for k, j in JOBS.items() if time.time() - j["t"] > 3600]:
                        JOBS.pop(k, None)
                threading.Thread(target=_run_job, args=(jid, req), daemon=True).start()
                return self._json({"id": jid})
            if u.path == "/api/exportar":
                pl = d.get("playlist")
                if not isinstance(pl, dict) or not isinstance(pl.get("tracks"), list):
                    return self._json({"error": "playlist no válida"}, 400)
                fmts = [f for f in d.get("formatos", FORMATS) if f in FORMATS]
                paths = export(pl, OUT, fmts)
                return self._json({"files": paths, "folder": os.path.dirname(paths[0]) if paths else OUT})
            if u.path == "/api/abrir-carpeta":
                folder = os.path.normpath(d.get("folder") or OUT)
                if not folder.startswith(os.path.normpath(OUT)):
                    return self._json({"error": "carpeta no permitida"}, 400)
                os.makedirs(folder, exist_ok=True)
                _open_folder(folder)
                return self._json({"ok": True})
            if u.path == "/api/ajustes":
                cfg = load_config()
                key = str(d.get("lastfm_api_key", "")).strip()
                if key and not key.isalnum():
                    return self._json({"error": "La clave de Last.fm solo tiene letras y números."}, 400)
                cfg["lastfm_api_key"] = key
                save_config(cfg)
                eng = build()
                ok = eng.lf.check() if eng.lf else None
                return self._json({"lastfm": bool(key), "ok": ok})
        except (ValueError, TypeError) as e:
            return self._json({"error": str(e)}, 400)
        except NetError as e:
            return self._json({"error": str(e)}, 502)
        return self._json({"error": "ruta"}, 404)


def _open_folder(folder: str) -> None:
    if sys.platform.startswith("win"):
        os.startfile(folder)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", folder])
    else:
        subprocess.Popen(["xdg-open", folder])


def _free_port(preferred: int) -> int:
    for p in [preferred] + list(range(preferred + 1, preferred + 20)):
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", p))
                return p
            except OSError:
                continue
    return 0


def serve(port: int | None = None, open_browser: bool = True) -> int:
    port = _free_port(port or int(load_config().get("port", 8660)))
    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    url = "http://127.0.0.1:%d/" % httpd.server_address[1]
    print("GhostPlaylist %s en %s  (Ctrl+C para cerrar)" % (__version__, url))
    if open_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return 0
