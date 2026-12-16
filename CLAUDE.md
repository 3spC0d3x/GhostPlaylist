# GhostPlaylist — notas para agentes

App local (Python 3.10+, solo biblioteca estándar) que crea playlists a partir de
canciones semilla + un encargo en texto libre ("bar de tapas, tranquilo, 2 horas").

## Uso por agente (sin interfaz)
```
python playlist.py crear -s "Artista - Canción" -s "..." -u "<encargo del cliente>" [-n 30 | --minutos 120] \
    [--cliente "Nombre"] [--perfil auto|bar|restaurante|...] [--explicitas si|no] [--max-artista 2] \
    [--popularidad 0..1] [--flujo plana|ola|subida|bajada] [--excluir "Artista"] --json
python playlist.py entender "<encargo>"     # ver qué perfil/tempo/época se deduce
python playlist.py buscar "texto"           # comprobar que una semilla existe
python playlist.py perfiles
```
`--json` imprime el resultado; los archivos (txt, csv, m3u8, json, html) van a `playlists/<fecha>-<cliente>/`.
Revisa siempre `warnings` del JSON (semillas no encontradas, filtros que relajó).

## Estructura
- `ghostplaylist/net.py` HTTP con caché en `datos/cache` y límite de ritmo (Deezer: 50 pet./5 s).
- `deezer.py` API pública Deezer (sin clave). `lastfm.py` opcional (clave en `config.local.json`, nunca en git).
- `contexts.py` perfiles de uso + lectura del encargo en español.
- `engine.py` candidatas → puntuación → selección con variedad → orden por flujo.
- `export.py` formatos. `server.py` + `web/` interfaz local en 127.0.0.1 con token por sesión.

## Pruebas
`python -m unittest discover -s tests -t .` (Deezer falso, sin red).

## Límites conocidos
- La API de Spotify ya no da recomendaciones a apps nuevas (nov 2024); por eso Deezer/Last.fm.
- El BPM de Deezer falta en bastantes canciones (se trata como neutro).
- El año es el del álbum; en recopilatorios puede salir más reciente.
