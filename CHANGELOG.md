# Cambios

Todos los cambios importantes de GHOST//PLAYLIST. Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/); versiones según [SemVer](https://semver.org/lang/es/).

## [Sin publicar]

### Añadido
- README en inglés (la versión en español pasa a `README.es.md`).
- Análisis de seguridad con CodeQL y avisos de Dependabot para las dependencias.
- GIF de demostración en el README (`assets/demo.gif`, con datos de prueba).

## [1.0.1] - 2026-12-16

### Añadido
- Filtro de Navidad: las canciones navideñas quedan fuera salvo que el encargo diga «Navidad».
- Coherencia de género con las semillas (géneros de los álbumes de Deezer).
- Etiquetas de Last.fm (balada, dance…) para afinar el perfil, si hay clave.
- Aviso cuando muchas canciones no traen BPM (pasa a menudo con éxitos latinos).
- Pruebas en GitHub Actions (Windows y Linux, Python 3.10 y 3.13) y releases automáticas desde este archivo.

### Cambiado
- El filtro de tempo es estricto: fuera las canciones a más de 12 BPM del rango del perfil.

## [1.0.0] - 2026-12-15

### Añadido
- App local en el navegador (`PLAYLIST.cmd`, `127.0.0.1:8660` con token por sesión) y línea de comandos para agentes (`playlist.py`, `--json`).
- De 1 a 10 semillas (texto o enlace de Spotify/Deezer) + encargo en texto libre + número de canciones o minutos.
- Candidatas de la radio del artista, artistas relacionados y Last.fm opcional; puntuación por semillas que coinciden.
- 14 perfiles de uso (bar, restaurante, gimnasio, boda…), flujos de energía y variedad por artista.
- Exportación a TXT, CSV, M3U8, JSON y ficha HTML para el cliente; historial.
- Caché local y límite de peticiones a Deezer.

[Sin publicar]: https://github.com/3spC0d3x/GhostPlaylist/compare/v1.0.1...HEAD
[1.0.1]: https://github.com/3spC0d3x/GhostPlaylist/releases/tag/v1.0.1
[1.0.0]: https://github.com/3spC0d3x/GhostPlaylist/releases/tag/v1.0.0
